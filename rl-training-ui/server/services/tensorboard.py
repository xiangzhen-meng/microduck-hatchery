"""Resolve an owned per-run TensorBoard, then proxy only its loopback service."""
import http.client
import json
from pathlib import Path
from urllib.parse import urlsplit
from adapters.process_inventory import process_identity
from server.domain import ApiError


class TensorboardService:
    def __init__(self, workspaces, runs):
        self.workspaces, self.runs = workspaces, runs

    def resolve(self, wid, rid):
        workspace = self.workspaces.get(wid)
        run = self.runs.get(wid, rid)
        path = Path(run['run_path']) / 'tensorboard.json'
        fallback = {'url': workspace.get('tensorboard_url', ''), 'run_path': run['run_path'],
                    'mapping_verified': False, 'managed': False, 'state': 'manual'}
        if not path.is_file():
            return fallback
        try:
            if path.stat().st_size > 65536:
                raise ValueError('service record too large')
            record = json.loads(path.read_text())
            repo = Path(workspace['repo_path']).resolve()
            directory = Path(run['run_path']).resolve()
            prefix = f'/api/v1/workspaces/{wid}/runs/{rid}/tensorboard/view'
            if (record['run_id'] != rid or Path(record['workspace']).resolve() != repo
                    or Path(record['run_directory']).resolve() != directory or repo not in directory.parents
                    or record['path_prefix'] != prefix):
                raise ValueError('service record does not match this workspace/run')
            result = {'url': None, 'run_path': str(directory), 'mapping_verified': True,
                      'managed': True, 'state': record['state'], 'port': record.get('port'),
                      'tensorboard_pid': (record.get('tensorboard') or {}).get('pid')}
            if record['state'] != 'running':
                return result
            process = process_identity(record['tensorboard']['pid'])
            args = process['args'] if process else []
            def flag(name):
                return args[args.index(name)+1] if name in args and args.index(name)+1 < len(args) else None
            if (not process or process['start_ticks'] != record['tensorboard']['start_ticks']
                    or 'tensorboard.main' not in args or flag('--logdir') != str(directory)
                    or flag('--host') != '127.0.0.1' or flag('--path_prefix') != prefix):
                result['state'] = 'stopped'
                return result
            port = record['port']
            if type(port) is not int or not 1 <= port <= 65535:
                raise ValueError('invalid TensorBoard port')
            result.update(url=prefix+'/', port=port)
            return result
        except (OSError, ValueError, KeyError, TypeError):
            raise ApiError(422, 'tensorboard_record_invalid', 'TensorBoard 绑定记录无效，请查看本次训练的 tensorboard.json')

    def proxy(self, handler, wid, rid):
        result = self.resolve(wid, rid)
        if not result.get('managed') or not result.get('url'):
            raise ApiError(409, 'tensorboard_unavailable', '本次训练的 TensorBoard 未运行，请查看服务记录或手动启动')
        body = None
        headers = {'Accept-Encoding': 'identity'}
        if handler.command == 'POST':
            origin = handler.headers.get('Origin')
            if ((origin and urlsplit(origin).netloc != handler.headers.get('Host'))
                    or handler.headers.get('Sec-Fetch-Site') == 'cross-site'):
                raise ApiError(403, 'origin_rejected', '仅允许当前页面来源的请求')
            try:
                size = int(handler.headers.get('Content-Length', '0'))
            except ValueError:
                raise ApiError(400, 'invalid_body', '请求长度无效')
            if not 0 <= size <= 1024 * 1024:
                raise ApiError(400, 'body_limit', 'TensorBoard 请求体过大')
            body = handler.rfile.read(size)
            headers['Content-Type'] = handler.headers.get('Content-Type', 'application/octet-stream')
        connection = http.client.HTTPConnection('127.0.0.1', result['port'], timeout=15)
        try:
            # Keep the per-run prefix and query intact for TensorBoard's relative assets/API.
            connection.request(handler.command, handler.path, body=body, headers=headers)
            response = connection.getresponse()
            body = response.read(32 * 1024 * 1024 + 1)
            if len(body) > 32 * 1024 * 1024:
                raise ApiError(502, 'tensorboard_response_limit', 'TensorBoard 单次响应超过 32 MB')
            extra = {}
            for name in ('Location', 'Content-Encoding'):
                if response.getheader(name):
                    extra[name] = response.getheader(name)
            handler.send_bytes(body, response.getheader('Content-Type') or 'application/octet-stream',
                               response.status, extra)
        except (OSError, http.client.HTTPException):
            raise ApiError(502, 'tensorboard_unreachable', 'TensorBoard 暂时不可访问，请查看服务日志')
        finally:
            connection.close()
