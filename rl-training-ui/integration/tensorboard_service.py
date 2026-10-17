"""A detached CPU service that owns TensorBoard for exactly one training process."""
import argparse
import fcntl
import hashlib
import http.client
import json
import os
import re
import signal
import subprocess
import threading
import time
import uuid
from pathlib import Path


def identity(pid):
    try:
        path = Path('/proc') / str(int(pid))
        fields = (path / 'stat').read_text().rsplit(')', 1)[1].split()
        if fields[0] == 'Z' or path.stat().st_uid != os.getuid():
            return None
        return {'pid': int(pid), 'start_ticks': int(fields[19]),
                'args': (path / 'cmdline').read_bytes().decode().rstrip('\0').split('\0')}
    except (OSError, ValueError, UnicodeError):
        return None


def same_process(expected):
    current = identity(expected['pid'])
    return bool(current and current['start_ticks'] == expected['start_ticks'])


def atomic(path, value):
    temporary = path.with_name(path.name + '.pending-' + uuid.uuid4().hex)
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    os.replace(temporary, path)


def start_tensorboard(repo, run_dir, run_id, training_pid=None):
    """Return an existing manager or submit a new one; never starts training."""
    repo, run_dir = Path(repo).resolve(), Path(run_dir).resolve()
    if repo not in run_dir.parents:
        raise ValueError('TensorBoard run must be inside its personal workspace')
    manifest = json.loads((run_dir / 'manifest.json').read_text())
    if manifest['run_id'] != run_id or manifest.get('run_state') not in ('starting', 'running'):
        raise ValueError('TensorBoard attachment requires this active run manifest')
    training = identity(training_pid or os.getpid())
    if not training:
        raise ValueError('Training process is not alive or does not belong to this account')
    if Path('/proc', str(training['pid']), 'cwd').resolve() != repo:
        raise ValueError('Training process belongs to a different workspace')
    path = run_dir / 'tensorboard.json'
    with (run_dir / '.tensorboard-launch.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if path.exists():
            previous = json.loads(path.read_text())
            manager = previous.get('manager')
            if (manager and same_process(manager) and previous.get('state') in ('starting', 'running')
                    and previous.get('training') == training):
                return previous
        wid = 'ws-' + hashlib.sha256(str(repo).encode()).hexdigest()[:12]
        prefix = f'/api/v1/workspaces/{wid}/runs/{run_id}/tensorboard/view'
        record = {'schema_version': 1, 'run_id': run_id, 'workspace': str(repo),
                  'run_directory': str(run_dir), 'training': training, 'manager': None,
                  'tensorboard': None, 'state': 'starting', 'port': None,
                  'path_prefix': prefix, 'proxy_url': prefix + '/', 'direct_url': None,
                  'stdout_log': str(run_dir / 'tensorboard.stdout.log'),
                  'manager_log': str(run_dir / 'tensorboard.supervisor.log'),
                  'started_at': time.time(), 'ended_at': None}
        atomic(path, record)
        command = ['/home/renatus/mjlab/mjlab.sh', str(repo), 'python', '-u', '-B',
                   str(Path(__file__).resolve()), '--serve', str(path)]
        env = dict(os.environ, CUDA_VISIBLE_DEVICES='', PYTHONDONTWRITEBYTECODE='1')
        try:
            with Path(record['manager_log']).open('ab', buffering=0) as output:
                child = subprocess.Popen(command, cwd=repo, env=env, stdin=subprocess.DEVNULL,
                                         stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
            record['manager'] = identity(child.pid)
            atomic(path, record)
        except Exception as error:
            record.update(state='failed', error=str(error), ended_at=time.time())
            atomic(path, record)
            raise
        return record


def serve(path):
    # Parent publishes the manager identity immediately after Popen.
    deadline = time.monotonic() + 5
    while True:
        record = json.loads(path.read_text())
        if record.get('manager') and record['manager']['pid'] == os.getpid():
            break
        if time.monotonic() > deadline:
            raise RuntimeError('Manager identity was not published')
        time.sleep(.05)
    stopped = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopped.set())
    signal.signal(signal.SIGINT, lambda *_: stopped.set())
    child = None
    try:
        if not same_process(record['training']):
            return
        command = ['/home/renatus/mjlab/mjlab.sh', record['workspace'], 'python', '-u', '-B',
                   '-m', 'tensorboard.main', '--logdir', record['run_directory'],
                   '--host', '127.0.0.1', '--port', '0', '--load_fast', 'false',
                   '--reload_interval', '10', '--path_prefix', record['path_prefix']]
        with Path(record['stdout_log']).open('wb', buffering=0) as output:
            child = subprocess.Popen(command, cwd=record['workspace'], stdin=subprocess.DEVNULL,
                                     stdout=output, stderr=subprocess.STDOUT)
        record['tensorboard'] = identity(child.pid)
        atomic(path, record)
        deadline = time.monotonic() + 45
        while not stopped.wait(.25):
            if not same_process(record['training']):
                return
            if child.poll() is not None:
                raise RuntimeError(f'TensorBoard exited: {child.returncode}; see {record["stdout_log"]}')
            log = Path(record['stdout_log']).read_text(errors='replace')[-65536:]
            match = re.search(r'http://127\.0\.0\.1:(\d+)', log)
            if match:
                port = int(match.group(1))
                connection = http.client.HTTPConnection('127.0.0.1', port, timeout=2)
                try:
                    connection.request('GET', record['path_prefix'] + '/data/plugins_listing')
                    response = connection.getresponse()
                    if response.status == 200:
                        response.read()
                        record.update(state='running', port=port,
                                      direct_url=f'http://127.0.0.1:{port}{record["path_prefix"]}/')
                        atomic(path, record)
                        break
                except OSError:
                    pass
                finally:
                    connection.close()
            if time.monotonic() > deadline:
                raise RuntimeError(f'TensorBoard startup timed out; see {record["stdout_log"]}')
        while not stopped.wait(1):
            if not same_process(record['training']):
                break
            if child.poll() is not None:
                raise RuntimeError(f'TensorBoard exited: {child.returncode}')
    except Exception as error:
        record.update(state='failed', error=str(error))
        print(str(error), flush=True)
    finally:
        # Only this exact child is signalled; no global process-name matching.
        if child and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=8)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=3)
        if record['state'] != 'failed':
            record['state'] = 'stopped'
        record['ended_at'] = time.time()
        atomic(path, record)


def stop_tensorboard(run_dir):
    path = Path(run_dir).resolve() / 'tensorboard.json'
    record = json.loads(path.read_text())
    manager = record.get('manager')
    if manager and same_process(manager):
        current = identity(manager['pid'])
        if str(path) not in current['args'] or str(Path(__file__).resolve()) not in current['args']:
            raise ValueError('Manager command does not match this run')
        os.kill(manager['pid'], signal.SIGTERM)
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serve', type=Path, required=True)
    serve(parser.parse_args().serve.resolve())
