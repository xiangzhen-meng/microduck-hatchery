import hashlib
from pathlib import Path
from urllib.parse import urlsplit
from server.domain import ApiError
DEMO = {'workspace_id': 'ws-demo', 'name': 'MicroDuck · 示例工作区', 'repo_path': None, 'logs_roots': [], 'auto_logs': True, 'tensorboard_url': '', 'source': 'fixture', 'capabilities': {'can_catalog': True, 'can_save_drafts': True, 'can_execute_training': False}}

class WorkspaceService:

    def __init__(self, repository, mode):
        self.repository, self.mode = (repository, mode)

    def list(self):
        items = self.repository.read('workspaces', [])
        removed = self.repository.read('removed_workspaces', [])
        if self.mode == 'fixture' and 'ws-demo' not in removed and (not any((w['workspace_id'] == 'ws-demo' for w in items))):
            items.insert(0, dict(DEMO))
        result = []
        for item in items:
            w = dict(item)
            w['capabilities'] = dict(w.get('capabilities', {}), can_execute_training=bool(getattr(self, 'training_enabled', False) and w['source'] == 'workspace'))
            w['auto_logs'] = w.get('auto_logs', True)
            w['discovered_logs_roots'] = []
            if w['auto_logs'] and w.get('repo_path'):
                base = Path(w['repo_path']).resolve()
                for name in ('logs', 'runs'):
                    candidate = base / name
                    real = candidate.resolve()
                    if candidate.is_dir() and base in real.parents and str(real) not in w['logs_roots']:
                        w['discovered_logs_roots'].append(str(real))
            result.append(w)
        return result

    def get(self, workspace_id):
        for w in self.list():
            if w['workspace_id'] == workspace_id:
                return w
        raise ApiError(404, 'workspace_missing', '工作区不存在')

    def validate_url(self, url):
        if not isinstance(url, str):
            raise ApiError(422, 'invalid_url', 'TensorBoard 地址必须为字符串')
        if url:
            p = urlsplit(url)
            if p.scheme not in ('http', 'https') or not p.netloc or p.username or p.password:
                raise ApiError(422, 'invalid_url', '请输入有效的 HTTP 或 HTTPS 地址')
        return url

    def add(self, data):
        raw = data.get('repo_path', '')
        if not isinstance(raw, str) or not Path(raw).is_absolute():
            raise ApiError(422, 'invalid_path', '请输入服务器上的源码绝对路径')
        p = Path(raw).resolve()
        for protected in (Path('/home/renatus/microduck_sim'), Path('/home/renatus/mjlab')):
            if p == protected or protected in p.parents:
                raise ApiError(422, 'protected_workspace', '该目录为受保护的共享来源，请选择自己的工作区')
        if not (p / 'src/mjlab_microduck').is_dir():
            suggestion = str(p / 'microduck_rl') if (p / 'microduck_rl/src/mjlab_microduck').is_dir() else None
            raise ApiError(422, 'invalid_workspace', '源码根目录需要包含 src/mjlab_microduck' + (f'；可选择 {suggestion}' if suggestion else ''))
        resolved = self.validate_logs(data.get('logs_roots', []))
        auto_logs = self.validate_auto_logs(data.get('auto_logs', True))
        name = data.get('name') or p.name
        if not isinstance(name, str) or len(name) > 100:
            raise ApiError(422, 'invalid_name', '工作区名称过长')
        w = {'workspace_id': 'ws-' + hashlib.sha256(str(p).encode()).hexdigest()[:12], 'name': name, 'repo_path': str(p), 'logs_roots': resolved, 'auto_logs': auto_logs, 'tensorboard_url': self.validate_url(data.get('tensorboard_url', '')), 'source': 'workspace', 'capabilities': {'can_catalog': True, 'can_save_drafts': True, 'can_execute_training': False}}
        with self.repository.lock:
            items = self.list()
            items = [x for x in items if x['workspace_id'] != w['workspace_id']]
            items.append(w)
            self.repository.write('workspaces', items)
            removed = self.repository.read('removed_workspaces', [])
            self.repository.write('removed_workspaces', [x for x in removed if x != w['workspace_id']])
        return self.get(w['workspace_id'])

    def update(self, workspace_id, data):
        with self.repository.lock:
            w = dict(self.get(workspace_id))
            if 'logs_roots' in data:
                w['logs_roots'] = self.validate_logs(data['logs_roots'])
            if 'auto_logs' in data:
                w['auto_logs'] = self.validate_auto_logs(data['auto_logs'])
            if 'tensorboard_url' in data:
                w['tensorboard_url'] = self.validate_url(data['tensorboard_url'])
            if 'name' in data:
                if not isinstance(data['name'], str) or len(data['name']) > 100:
                    raise ApiError(422, 'invalid_name', '名称格式无效')
                w['name'] = data['name']
            items = [x for x in self.list() if x['workspace_id'] != workspace_id] + [w]
            self.repository.write('workspaces', items)
            return self.get(workspace_id)

    def validate_logs(self, logs):
        if not isinstance(logs, list) or len(logs) > 8:
            raise ApiError(422, 'invalid_logs', '最多登记 8 个已有日志根目录')
        resolved = []
        for raw in logs:
            if not isinstance(raw, str) or not Path(raw).is_absolute() or not Path(raw).is_dir():
                raise ApiError(422, 'invalid_logs', '日志根目录需为已有的服务器绝对路径')
            real = str(Path(raw).resolve())
            if real not in resolved:
                resolved.append(real)
        return resolved

    def validate_auto_logs(self, value):
        if not isinstance(value, bool):
            raise ApiError(422, 'invalid_auto_logs', '自动识别开关需要为布尔值')
        return value

    def remove(self, workspace_id):
        with self.repository.lock:
            self.get(workspace_id)
            items = [x for x in self.list() if x['workspace_id'] != workspace_id]
            self.repository.write('workspaces', items)
            removed = self.repository.read('removed_workspaces', [])
            self.repository.write('removed_workspaces', sorted(set(removed + [workspace_id])))
        return {'workspace_id': workspace_id, 'removed': True, 'files_preserved': True}
