"""Owns only UI-created evaluation workers. No numerical dependencies here."""
import hashlib
import json
import os
import struct
import subprocess
import threading
import time
import uuid
from collections import OrderedDict, deque
from pathlib import Path
from server.domain import ApiError

ROOT = Path(__file__).resolve().parents[2]
TERMINAL = {'stopped', 'failed', 'finished'}

class EvaluationManager:
    def __init__(self, directory, device='cuda:0'):
        self.directory = Path(directory) / 'evaluations'
        self.device = device
        self.lock = threading.RLock()
        self.sessions = {}
        self.closed = False

    def worker_command(self, session, request):
        script = 'model_preview.py' if session.get('kind') == 'model' else 'main.py'
        return ['/home/renatus/mjlab/mjlab.sh', session['repo_path'], 'python', '-u',
                str(ROOT / 'workers/evaluation' / script), str(request)]

    def create(self, spec, source, checkpoint):
        with self.lock:
            if self.closed: raise ApiError(503, 'server_closing', '测试管理器已关闭')
            if any(s['status'] not in TERMINAL or (s['_process'] and s['_process'].poll() is None) for s in self.sessions.values()):
                raise ApiError(409, 'evaluation_busy', '已有策略测试占用测试槽位，请先停止该会话')
            for old in self.sessions.values(): old['_frames'].clear()
            while len(self.sessions) >= 32: self.sessions.pop(next(iter(self.sessions)))
            sid = 'eval-' + uuid.uuid4().hex
            directory = self.directory / sid
            directory.mkdir(parents=True)
            session = dict(spec, session_id=sid, status='starting', generation=1, frame_seq=0,
                           message='正在冻结模型并加载测试环境…', created_at=time.time(), device=self.device)
            session.update(_directory=directory, _process=None, _last_seen=time.monotonic(),
                           _created=time.monotonic(), _frames=OrderedDict(), _commands=OrderedDict(),
                           _errors=deque(maxlen=20), _lock=threading.RLock(), _stop=threading.Event())
            session['_changed']=threading.Condition(session['_lock'])
            self.sessions[sid] = session
            threading.Thread(target=self._launch, args=(session, Path(source) if source else None, checkpoint), daemon=True).start()
            return self.public(session)

    @staticmethod
    def public(session):
        return {k: v for k, v in session.items() if not k.startswith('_')}

    @staticmethod
    def _freeze(source, destination, identity):
        # A private copy avoids loading a checkpoint concurrently overwritten by training.
        digest = hashlib.sha256()
        with source.open('rb') as incoming, destination.open('xb') as outgoing:
            before = os.fstat(incoming.fileno())
            signature = lambda s: f'{s.st_dev}:{s.st_ino}:{s.st_size}:{s.st_mtime_ns}:{s.st_ctime_ns}'
            if signature(before) != identity or before.st_size > 2 * 1024**3:
                raise RuntimeError('所选模型发生变化或超过 2 GiB，请重新选择')
            while chunk := incoming.read(1024 * 1024):
                digest.update(chunk)
                outgoing.write(chunk)
            if signature(os.fstat(incoming.fileno())) != identity or signature(source.stat()) != identity:
                raise RuntimeError('模型复制期间发生变化，请刷新后重试')
        return digest.hexdigest()

    def _launch(self, s, source, checkpoint):
        process = None
        read_fd = write_fd = None
        try:
            directory = s['_directory']
            if source is not None:
                s['checkpoint_sha256'] = self._freeze(source, directory / 'policy.pt', checkpoint['identity'])
                agent = Path(s['run_path']) / 'params/agent.yaml'
                if agent.is_file():
                    if agent.stat().st_size > 1024 * 1024: raise RuntimeError('agent.yaml 超过 1 MiB')
                    raw = agent.read_bytes()
                    (directory / 'agent.yaml').write_bytes(raw)
                    s['agent_sha256'] = hashlib.sha256(raw).hexdigest()
            model_path = Path(s['model']['compiled_path'])
            snapshot = model_path.read_bytes()
            if hashlib.sha256(snapshot).hexdigest() != s['model']['model_sha256']:
                raise RuntimeError('所选机体模型发生变化，请重新加载模型详情')
            (directory / 'selected-model.mjb').write_bytes(snapshot)
            spec = self.public(s)
            (directory / 'request.json').write_text(json.dumps(spec, ensure_ascii=False))
            read_fd, write_fd = os.pipe()
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', MUJOCO_GL='egl',
                       RL_UI_CHANNEL_FD=str(write_fd), TMPDIR=str(directory),
                       MUJOCO_EGL_DEVICE_ID=self.device.split(':')[-1],
                       MPLCONFIGDIR=str(directory / 'matplotlib'), WARP_CACHE_PATH=str(self.directory.parent / 'runtime-cache/warp'))
            for key in ('WORLD_SIZE', 'RANK', 'LOCAL_RANK', 'MASTER_ADDR', 'MASTER_PORT'):
                env.pop(key, None)
            with s['_lock']:
                if s['_stop'].is_set():
                    return
                process = subprocess.Popen(self.worker_command(s, directory / 'request.json'),
                                           stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                           env=env, pass_fds=(write_fd,), start_new_session=True)
                s['_process'] = process
            os.close(write_fd); write_fd = None
            threading.Thread(target=self._errors, args=(s,), daemon=True).start()
            threading.Thread(target=self._watch, args=(s,), daemon=True).start()
            with os.fdopen(read_fd, 'rb') as channel:
                read_fd = None
                while True:
                    prefix = self._exact(channel, 4)
                    if not prefix: break
                    size = struct.unpack('!I', prefix)[0]
                    if size > 256 * 1024: raise RuntimeError('worker 元数据超出限制')
                    message = json.loads(self._exact(channel, size))
                    payload_size = message.pop('payload_size', 0)
                    if not isinstance(payload_size, int) or not 0 <= payload_size <= 4 * 1024**2:
                        raise RuntimeError('worker 画面超出限制')
                    payload = self._exact(channel, payload_size)
                    with s['_lock']:
                        if s['_stop'].is_set(): break
                        if message['kind'] == 'frame':
                            if message['generation'] < s['generation']: continue
                            seq = message['frame_seq']
                            s['_frames'][seq] = (message, payload)
                            while len(s['_frames']) > 16: s['_frames'].popitem(last=False)
                            s['frame_seq'], s['generation'] = seq, message['generation']
                        else:
                            s.update({k: v for k, v in message.items() if k not in ('kind',) and not k.startswith('_')})
                        s['_changed'].notify_all()
                        if message['kind'] != 'frame': self._persist(s)
            process.wait(timeout=3)
            with s['_lock']:
                if s['status'] not in TERMINAL:
                    s['status'] = 'failed' if process.returncode else 'finished'
                    s['message'] = ''.join(s['_errors'])[-2000:] or '测试进程已结束'
        except Exception as exc:
            with s['_lock']:
                if not s['_stop'].is_set(): s.update(status='failed', message=str(exc))
        finally:
            for fd in (read_fd, write_fd):
                if fd is not None: os.close(fd)
            if process and process.poll() is None:
                process.terminate()
                try: process.wait(timeout=5)
                except subprocess.TimeoutExpired: process.kill(); process.wait(timeout=5)
            with s['_changed']:s['_changed'].notify_all()
            self._persist(s)

    @staticmethod
    def _exact(channel, size):
        value = bytearray()
        while len(value) < size:
            chunk = channel.read(size - len(value))
            if not chunk:
                if not value: return b''
                raise RuntimeError('worker 通道意外关闭')
            value.extend(chunk)
        return bytes(value)

    def _persist(self, s):
        with s['_lock']:
            tmp = s['_directory'] / 'session.pending'
            tmp.write_text(json.dumps(self.public(s), ensure_ascii=False, allow_nan=False))
            os.replace(tmp, s['_directory'] / 'session.json')

    def _errors(self, s):
        with (s['_directory'] / 'worker.stderr.log').open('w') as log:
            for line in iter(s['_process'].stderr.readline, b''):
                value = line.decode(errors='replace')[-2000:]
                s['_errors'].append(value)
                if log.tell() < 2 * 1024**2: log.write(value); log.flush()

    def _watch(self, s):
        while not s['_stop'].wait(1):
            if s['status'] in TERMINAL: return
            age = time.monotonic() - s['_created']
            unseen = time.monotonic() - s['_last_seen']
            limit = s['profile'].get('max_wall_seconds')
            expired = limit is not None and age > limit
            if expired or unseen > 30:
                self.stop(s['workspace_id'], s['session_id'], '测试时限结束' if expired else '页面连接已离开')
                return

    def get(self, wid, sid):
        with self.lock:
            s = self.sessions.get(sid)
        if not s or s['workspace_id'] != wid:
            raise ApiError(404, 'session_missing', '测试会话不存在于这个工作区')
        s['_last_seen'] = time.monotonic()
        return s

    def command(self, wid, sid, data):
        s = self.get(wid, sid)
        cid = data.get('command_id')
        if not isinstance(cid, str) or not 1 <= len(cid) <= 100:
            raise ApiError(422, 'command_id', '控制请求需要唯一 command_id')
        with s['_lock']:
            if cid in s['_commands']: return s['_commands'][cid]
            if s['status'] not in ('paused', 'running') or not s['_process']:
                raise ApiError(409, 'session_unavailable', '当前测试尚未就绪或已经结束')
            if data.get('generation') != s['generation']:
                raise ApiError(409, 'stale_generation', '控制来自旧测试状态，请刷新当前会话')
            command = json.dumps(data, allow_nan=False).encode() + b'\n'
            try:
                s['_process'].stdin.write(command); s['_process'].stdin.flush()
            except (BrokenPipeError, OSError) as exc:
                raise ApiError(409, 'worker_closed', '测试进程已经关闭') from exc
            result = {'command_id': cid, 'accepted': True}
            s['_commands'][cid] = result
            while len(s['_commands']) > 256: s['_commands'].popitem(last=False)
            return result

    def stop(self, wid, sid, message='测试已停止'):
        s = self.get(wid, sid)
        with s['_lock']:
            s['_stop'].set()
            if s['status'] not in TERMINAL: s.update(status='stopped', message=message)
            s['_changed'].notify_all()
            process = s['_process']
            if process and process.poll() is None:
                process.terminate()
                def reap():
                    try: process.wait(timeout=5)
                    except subprocess.TimeoutExpired: process.kill(); process.wait(timeout=5)
                threading.Thread(target=reap, daemon=True).start()
        self._persist(s)
        return self.public(s)

    def close(self):
        self.closed = True
        for s in list(self.sessions.values()):
            self.stop(s['workspace_id'], s['session_id'])
        for s in self.sessions.values():
            process = s['_process']
            if process and process.poll() is None:
                try: process.wait(timeout=5)
                except subprocess.TimeoutExpired: process.kill(); process.wait(timeout=5)
