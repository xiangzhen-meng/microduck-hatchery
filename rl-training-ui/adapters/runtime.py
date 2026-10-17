"""Owned CPU reader workers; no framework imports in the HTTP process."""
import atexit
import json
import os
import queue
import subprocess
import threading
import time
from collections import deque
from pathlib import Path
from server.domain import ApiError

ROOT = Path(__file__).resolve().parents[1]
POOL_LIMIT = 8
_workers = {}
_pool_lock = threading.RLock()

class ReadWorker:
    def __init__(self, repo_path, script):
        self.lock = threading.RLock()
        self.last_used = time.monotonic()
        self.users = 0
        self.output, self.errors = queue.Queue(), deque(maxlen=20)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', CUDA_VISIBLE_DEVICES='',
                   MPLCONFIGDIR='/tmp/rl-ui-matplotlib')
        self.process = subprocess.Popen(
            ['/home/renatus/mjlab/mjlab.sh', repo_path, 'python', '-u',
             str(ROOT / 'adapters/read_worker.py'), script],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, bufsize=1, env=env)
        threading.Thread(target=self._read_output, daemon=True).start()
        threading.Thread(target=self._read_errors, daemon=True).start()

    def _read_output(self):
        for line in self.process.stdout:
            if line.startswith('__RL_UI_JSON__'):
                self.output.put(line[len('__RL_UI_JSON__'):])
        self.output.put(None)

    def _read_errors(self):
        for line in self.process.stderr:
            self.errors.append(line[-500:])

    def read(self, arguments):
        with self.lock:
            try:
                self.process.stdin.write(json.dumps({'arguments': list(arguments)}) + '\n')
                self.process.stdin.flush()
                message = self.output.get(timeout=45)
                if message is None:
                    raise OSError('只读读取进程已退出：' + ''.join(self.errors)[-1800:])
                response = json.loads(message)
                if 'error' in response:
                    raise ApiError(503, 'probe_failed', '只读数据读取异常：' + response['error'])
                self.last_used = time.monotonic()
                return response['data']
            except queue.Empty as exc:
                self.close()
                raise ApiError(503, 'probe_timeout', '只读日志加载超过 45 秒，请稍后重试') from exc
            except (OSError, ValueError) as exc:
                self.close()
                raise ApiError(503, 'probe_unavailable', '只读数据读取失败：' + str(exc)) from exc

    def close(self):
        # Only this Popen child is stopped; never touch training or other processes.
        with self.lock:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=2)
            for pipe in (self.process.stdin, self.process.stdout, self.process.stderr):
                pipe.close()


def close_workers(repo_path=None, script=None):
    with _pool_lock:
        keys = [k for k in _workers if (repo_path is None or k[0] == repo_path)
                and (script is None or k[1] == script)]
        workers = [_workers.pop(k) for k in keys]
    for worker in workers:
        worker.close()


def probe(workspace, script, arguments=()):
    if script not in ('catalog_probe.py', 'log_probe.py', 'model_probe.py'):
        raise ApiError(500, 'probe_protocol', '不支持的只读适配器')
    key = (workspace['repo_path'], script)
    with _pool_lock:
        worker = _workers.get(key)
        if worker is None or worker.process.poll() is not None:
            if worker:
                worker.close()
                del _workers[key]
            if len(_workers) >= POOL_LIMIT:
                for old_key, old in sorted(_workers.items(), key=lambda item: item[1].last_used):
                    if old.users == 0:
                        old.close()
                        del _workers[old_key]
                        break
                else:
                    raise ApiError(503, 'reader_busy', '只读读取进程繁忙，请稍后重试')
            try:
                worker = _workers[key] = ReadWorker(*key)
            except OSError as exc:
                raise ApiError(503, 'probe_unavailable', '无法启动只读读取进程：' + str(exc)) from exc
        # Pin without waiting on its RPC lock, so other workspaces stay independent.
        worker.users += 1
    try:
        return worker.read(arguments)
    finally:
        with _pool_lock:
            worker.users -= 1

atexit.register(close_workers)
