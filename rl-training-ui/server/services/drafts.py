import uuid
from datetime import datetime, timezone
from server.domain import ApiError, validate_value

class DraftService:

    def __init__(self, repository, catalog):
        self.repository, self.catalog = (repository, catalog)

    def list(self, wid):
        return [x for x in self.repository.read('drafts', []) if x['workspace_id'] == wid]

    def validate(self, wid, data):
        cfg = self.catalog.config(wid, data.get('task_id'))
        if data.get('base_config_revision') != cfg['config_revision']:
            raise ApiError(409, 'config_changed', '任务配置版本已变化，请重新查看差异')
        fields = {x['path']: x for x in cfg['fields']}
        for r in cfg['rewards']:
            fields['env.rewards.' + r['name'] + '.weight'] = {'path': 'env.rewards.' + r['name'] + '.weight', 'type': 'number'}
            for k, v in r.get('params', {}).items():
                if isinstance(v, (int, float)) and (not isinstance(v, bool)):
                    path = 'env.rewards.' + r['name'] + '.params.' + k
                    fields[path] = {'path': path, 'type': 'number'}
        baseline=data.get('baseline')
        if baseline is not None:
            if not isinstance(baseline,dict) or not isinstance(baseline.get('values'),dict) or not isinstance(baseline.get('label'),str) or len(baseline['label'])>200 or not isinstance(baseline.get('run_id'),str):
                raise ApiError(422,'invalid_baseline','当前任务配置来源无效')
            for path,value in baseline['values'].items():
                if path not in fields:raise ApiError(422,'unknown_field','配置来源含不支持字段')
                validate_value(fields[path],value)
        overrides = data.get('overrides', {})
        if not isinstance(overrides, dict):
            raise ApiError(422, 'invalid_overrides', '配置覆盖应为对象')
        for path, value in overrides.items():
            if path not in fields or not fields[path].get('editable', True):
                raise ApiError(422, 'unknown_field', '该字段不可编辑：' + path)
            validate_value(fields[path], value)
        notes = data.get('notes', '')
        if not isinstance(notes, str) or len(notes) > 10000:
            raise ApiError(422, 'invalid_notes', '实验备注过长')
        return cfg, dict(overrides), notes

    def save(self, wid, data):
        cfg, overrides, notes = self.validate(wid, data)
        with self.repository.lock:
            all_drafts = self.repository.read('drafts', [])
            previous = next((x for x in all_drafts if x['workspace_id'] == wid and x['draft_id'] == data.get('draft_id')), None)
            if data.get('draft_id') and (not previous):
                raise ApiError(404, 'draft_missing', '草稿不存在')
            if previous and previous['draft_revision'] != data.get('draft_revision'):
                raise ApiError(409, 'draft_changed', '草稿已被另一个页面修改')
            item = {'draft_id': previous['draft_id'] if previous else 'draft-' + uuid.uuid4().hex[:12], 'workspace_id': wid, 'task_id': cfg['task_id'], 'base_config_revision': cfg['config_revision'], 'draft_revision': previous['draft_revision'] + 1 if previous else 1, 'overrides': overrides, 'notes': notes, 'baseline': data.get('baseline'), 'saved_at': datetime.now(timezone.utc).isoformat()}
            all_drafts = [x for x in all_drafts if x['draft_id'] != item['draft_id']] + [item]
            self.repository.write('drafts', all_drafts)
            return item

    def remove(self, wid, draft_id):
        with self.repository.lock:
            items = self.repository.read('drafts', [])
            if not any(x['workspace_id'] == wid and x['draft_id'] == draft_id for x in items):
                raise ApiError(404, 'draft_missing', '草稿不存在')
            self.repository.write('drafts', [x for x in items if not (x['workspace_id'] == wid and x['draft_id'] == draft_id)])
        return {'draft_id': draft_id, 'removed': True, 'files_preserved': True}
