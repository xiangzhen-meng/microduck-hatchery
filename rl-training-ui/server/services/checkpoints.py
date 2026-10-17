"""Read-only checkpoint inventory. Enumeration never deserializes a model."""
import hashlib
import os
import re
import time
from pathlib import Path
from server.domain import ApiError

class CheckpointService:
    def __init__(self, runs):
        self.runs = runs

    def list(self, wid, rid):
        run = self.runs.get(wid, rid)
        if run['source'] == 'fixture':
            return {'run_id': rid, 'source': 'fixture', 'checkpoints': [], 'notice': '样例记录没有真实模型，请选择个人工作区。'}
        root = Path(run['run_path']).resolve()
        items = []
        # Follow neither directory symlinks nor files outside this record.
        for directory, dirs, files in os.walk(root, followlinks=False):
            dirs[:] = [d for d in dirs if not (Path(directory) / d).is_symlink()]
            for name in files:
                if not name.endswith('.pt'):
                    continue
                path = Path(directory) / name
                real = path.resolve()
                if root not in real.parents or not real.is_file():
                    continue
                stat = real.stat()
                relative = path.relative_to(root).as_posix()
                match = re.fullmatch(r'model_(\d+)\.pt', name)
                items.append({'checkpoint_id': 'pt-' + hashlib.sha256(relative.encode()).hexdigest()[:20],
                              'filename': relative, 'size_bytes': stat.st_size, 'modified_at': stat.st_mtime,
                              'iteration': int(match[1]) if match else None,
                              'identity': f'{stat.st_dev}:{stat.st_ino}:{stat.st_size}:{stat.st_mtime_ns}:{stat.st_ctime_ns}',
                              'ready': stat.st_size > 0 and time.time() - stat.st_mtime >= 3})
        items.sort(key=lambda x: (x['iteration'] if x['iteration'] is not None else -1, x['modified_at'], x['filename']), reverse=True)
        return {'run_id': rid, 'source': 'filesystem', 'checkpoints': items, 'notice': '列出记录目录内全部 .pt；iteration 仅来自文件名，不代表测试进度。'}

    def resolve(self, wid, rid, cid):
        inventory = self.list(wid, rid)
        item = next((x for x in inventory['checkpoints'] if x['checkpoint_id'] == cid), None)
        if item is None:
            raise ApiError(404, 'checkpoint_missing', '所选记录内找不到该 .pt，请刷新模型列表')
        if not item['ready']:
            raise ApiError(409, 'checkpoint_writing', '模型仍可能在写入，请稍后刷新')
        root = Path(self.runs.get(wid, rid)['run_path']).resolve()
        path = (root / item['filename']).resolve()
        if root not in path.parents:
            raise ApiError(422, 'checkpoint_path', '模型必须位于所选记录内')
        return path, item
