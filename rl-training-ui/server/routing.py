"""HTTP transport only: route dispatch, envelopes, static files and SSE."""
import json, mimetypes, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, unquote, parse_qs
from server.domain import ApiError
from server.visualization_routes import dispatch_visualization
from server.training_routes import dispatch_training

class StudioServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, services, web_root):
        self.services, self.web_root = (services, Path(web_root).resolve())
        super().__init__(address, Handler)

class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        pass

    def reply(self, data, status=200):
        body = json.dumps({'schema_version': 1, 'request_id': uuid.uuid4().hex[:12], 'data': data}, ensure_ascii=False, allow_nan=False).encode()
        self.send_bytes(body, 'application/json; charset=utf-8', status)

    def send_bytes(self, body, mime, status=200, headers=None):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def body(self):
        origin = self.headers.get('Origin')
        host = self.headers.get('Host')
        if origin and urlsplit(origin).netloc != host:
            raise ApiError(403, 'origin_rejected', '仅允许当前页面来源的写入请求')
        if self.headers.get('Sec-Fetch-Site') == 'cross-site':
            raise ApiError(403, 'origin_rejected', '不允许跨站写入')
        try:
            size = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            raise ApiError(400, 'invalid_body', '请求长度无效')
        if size < 0 or size > 65536:
            raise ApiError(400, 'body_limit', '请求体过大')
        try:
            data = json.loads(self.rfile.read(size))
        except (ValueError, UnicodeDecodeError):
            raise ApiError(400, 'invalid_json', '请求体不是有效 JSON')
        if not isinstance(data, dict):
            raise ApiError(400, 'invalid_json', '请求体需要为对象')
        return data

    def handle_request(self):
        try:
            self.dispatch()
        except ApiError as e:
            body = json.dumps({'schema_version': 1, 'request_id': uuid.uuid4().hex[:12], 'error': {'code': e.code, 'message': e.message, 'field_errors': e.field_errors}}, ensure_ascii=False).encode()
            self.send_bytes(body, 'application/json; charset=utf-8', e.status)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            print('请求异常：', type(e).__name__, str(e), flush=True)
            self.send_bytes(json.dumps({'schema_version': 1, 'request_id': uuid.uuid4().hex[:12], 'error': {'code': 'internal_error', 'message': '服务异常，详情已写入服务终端', 'field_errors': []}}).encode(), 'application/json', 500)

    def do_GET(self):
        self.handle_request()

    def do_HEAD(self):
        self.handle_request()

    def do_POST(self):
        self.handle_request()

    def do_PATCH(self):
        self.handle_request()

    def do_DELETE(self):
        self.handle_request()

    def dispatch(self):
        url = urlsplit(self.path)
        parts = [unquote(x) for x in url.path.strip('/').split('/')]
        sv = self.server.services
        if url.path == '/api/v1/health':
            return self.reply({'status': 'ok', 'mode': sv['mode'], 'training_enabled': sv['training_manager'].enabled})
        if dispatch_training(self, parts):
            return
        if parts[:3] == ['api', 'v1', 'workspaces']:
            if len(parts) == 3:
                if self.command == 'GET':
                    return self.reply(sv['workspaces'].list())
                if self.command == 'POST':
                    return self.reply(sv['workspaces'].add(self.body()), 201)
            if len(parts) < 4:
                raise ApiError(404, 'route_missing', '接口不存在')
            wid = parts[3]
            sv['workspaces'].get(wid)
            if len(parts) == 4 and self.command == 'DELETE':
                self.body()
                return self.reply(sv['workspaces'].remove(wid))
            if len(parts) == 4 and self.command == 'PATCH':
                return self.reply(sv['workspaces'].update(wid, self.body()))
            tail = parts[4:]
            if (len(tail) >= 4 and tail[0] == 'runs' and tail[2:4] == ['tensorboard', 'view']
                    and self.command in ('GET', 'HEAD', 'POST')):
                return sv['tensorboard'].proxy(self, wid, tail[1])
            if dispatch_visualization(self, wid, tail, parse_qs(url.query)):
                return
            if tail == ['catalog'] and self.command == 'GET':
                return self.reply(sv['catalog'].list(wid))
            if tail == ['refresh'] and self.command == 'POST':
                self.body()
                return self.reply(sv['catalog'].list(wid, True))
            if len(tail) == 3 and tail[0] == 'tasks' and (tail[2] == 'config') and (self.command == 'GET'):
                return self.reply(sv['catalog'].config(wid, tail[1]))
            if tail == ['drafts']:
                if self.command == 'GET':
                    return self.reply(sv['drafts'].list(wid))
                if self.command == 'POST':
                    return self.reply(sv['drafts'].save(wid, self.body()), 201)
            if len(tail) == 2 and tail[0] == 'drafts' and self.command == 'DELETE':
                self.body()
                return self.reply(sv['drafts'].remove(wid, tail[1]))
            if tail == ['runs']:
                if self.command == 'GET':
                    query = parse_qs(url.query)
                    return self.reply(sv['runs'].list(wid, query.get('include_removed') == ['true'], query.get('refresh') == ['true']))
                if self.command == 'POST':
                    return self.reply(sv['runs'].register(wid, self.body()), 201)
            if tail == ['runs', 'discovery'] and self.command == 'GET':
                result = sv['runs'].discovery(wid)
                return self.reply({k: v for k, v in result.items() if k != 'runs'})
            if len(tail) == 2 and tail[0] == 'runs' and self.command == 'DELETE':
                self.body()
                return self.reply(sv['runs'].set_removed(wid, tail[1], True))
            if len(tail) == 3 and tail[0] == 'runs' and tail[2] == 'restore' and self.command == 'POST':
                self.body()
                return self.reply(sv['runs'].set_removed(wid, tail[1], False))
            if len(tail) >= 2 and tail[0] == 'runs' and (self.command == 'GET'):
                rid = tail[1]
                if len(tail) == 2:
                    return self.reply(sv['runs'].get(wid, rid))
                if tail[2:] == ['evaluations']:
                    return self.reply(sv['evaluation_history'].list(wid, rid))
                if tail[2] == 'snapshot':
                    return self.reply(sv['events'].snapshot(wid, rid))
                if tail[2] == 'tensorboard':
                    return self.reply(sv['tensorboard'].resolve(wid, rid))
                if tail[2] == 'events':
                    return self.stream(wid, rid, parse_qs(url.query))
            raise ApiError(404, 'route_missing', '接口不存在')
        if parts[:2] == ['api', 'v1'] or self.command not in ('GET', 'HEAD'):
            raise ApiError(404, 'route_missing', '接口不存在')
        if url.path == '/favicon.ico':
            return self.send_bytes(b'', 'image/x-icon', 204)
        relative = unquote(url.path).lstrip('/') or 'index.html'
        file = (self.server.web_root / relative).resolve()
        if self.server.web_root not in file.parents or not file.is_file():
            raise ApiError(404, 'file_missing', '页面资源不存在')
        return self.send_bytes(file.read_bytes(), mimetypes.guess_type(str(file))[0] or 'application/octet-stream')

    def stream(self, wid, rid, query):
        events = self.server.services['events']
        first = events.snapshot(wid, rid)
        cursor = self.headers.get('Last-Event-ID') or query.get('after', [first['cursor']])[0]
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
        self.send_header('Cache-Control', 'no-cache')
        self.send_header('X-Accel-Buffering', 'no')
        self.end_headers()
        heartbeat = time.monotonic()
        try:
            while True:
                for event in events.after(wid, rid, cursor):
                    cursor = event['cursor']
                    body = json.dumps(event, ensure_ascii=False, allow_nan=False)
                    self.wfile.write(('id: ' + cursor + '\nevent: ' + event['event_type'] + '\ndata: ' + body + '\n\n').encode())
                    self.wfile.flush()
                    if event['event_type'] == 'snapshot_required':
                        return
                if time.monotonic() - heartbeat > 10:
                    self.wfile.write(b': heartbeat\n\n')
                    self.wfile.flush()
                    heartbeat = time.monotonic()
                time.sleep(1)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except ApiError as exc:
            self.wfile.write(('event: source_stale\ndata: ' + json.dumps({'schema_version': 1, 'workspace_id': wid, 'run_id': rid, 'event_type': 'source_stale', 'cursor': cursor, 'observed_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'data': {'message': exc.message}}, ensure_ascii=False) + '\n\n').encode())
            self.wfile.flush()
