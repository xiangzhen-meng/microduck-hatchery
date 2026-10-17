"""Read completed assessment reports from the selected run; never launch an evaluation."""
import copy
import json
import math
import re
import threading
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path


class EvaluationHistoryService:
    def __init__(self, runs):
        self.runs = runs
        self.cache = OrderedDict()
        self.lock = threading.RLock()

    @staticmethod
    def numbers(values):
        return {key: value for key, value in values.items()
                if isinstance(key, str) and (value is None or
                    type(value) in (int, float) and math.isfinite(value))}

    def report(self, path, run):
        before = path.stat()
        signature = (before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
        if before.st_size > 16 * 1024**2:
            raise ValueError('评估报告超过 16 MiB')
        key = str(path)
        with self.lock:
            cached = self.cache.get(key)
            if cached and cached[0] == signature:
                self.cache.move_to_end(key)
                return copy.deepcopy(cached[1])
        data = json.loads(path.read_text())
        after = path.stat()
        if signature != (after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError('评估报告正在写入，请稍后刷新')
        step = int(re.fullmatch(r'model_(\d+)\.json', path.name)[1])
        checkpoint = f'model_{step}.pt'
        if not isinstance(data, dict) or type(data.get('iteration')) is not int or data['iteration'] != step:
            raise ValueError('报告轮数与文件名不一致')
        saved_checkpoint = Path(data.get('checkpoint', ''))
        if not saved_checkpoint.is_absolute() or saved_checkpoint.parent.resolve() != run or saved_checkpoint.name != checkpoint:
            raise ValueError('报告不属于所选记录的 checkpoint')
        overall, classes = data.get('overall'), data.get('classes')
        if not isinstance(overall, dict) or not isinstance(classes, dict):
            raise ValueError('评估汇总尚未完整保存')
        attempts, successes, rate = (overall.get(k) for k in ('attempts', 'successes', 'success_rate'))
        if (type(attempts) is not int or attempts <= 0 or type(successes) is not int
                or not 0 <= successes <= attempts or type(rate) not in (int, float)
                or not math.isfinite(rate) or abs(rate - successes / attempts) > 1e-6):
            raise ValueError('评估次数或成功率无效')
        settings = data.get('settings') if isinstance(data.get('settings'), dict) else {}
        saved_settings = self.numbers(settings)
        seeds = settings.get('seeds')
        if isinstance(seeds, list) and all(type(seed) is int for seed in seeds):
            saved_settings['seeds'] = seeds
        result = {'iteration': step, 'checkpoint': checkpoint, 'filename': path.name,
                  'completed_at': datetime.fromtimestamp(before.st_mtime, timezone.utc).isoformat(),
                  'overall': self.numbers(overall),
                  'classes': {name: self.numbers(values) for name, values in classes.items()
                              if isinstance(name, str) and isinstance(values, dict)},
                  'settings': saved_settings,
                  'criteria': self.numbers(data['criteria']) if isinstance(data.get('criteria'), dict) else {}}
        for field, kinds in (('kind', (str,)), ('duration_s', (int, float)), ('action_mode', (str,)),
                             ('extra_pushes', (bool,)), ('observation_noise', (bool,)),
                             ('standing_in_recovery_denominator', (bool,)), ('checkpoint_sha256', (str,))):
            value = data.get(field)
            if type(value) in kinds and (type(value) not in (int, float) or math.isfinite(value)):
                result[field] = value
        # Keep aggregate results, not the potentially large per-episode records.
        with self.lock:
            self.cache[key] = (signature, copy.deepcopy(result))
            self.cache.move_to_end(key)
            while len(self.cache) > 256:
                self.cache.popitem(last=False)
        return result

    def list(self, wid, rid):
        selected = self.runs.get(wid, rid)
        result = {'workspace_id': wid, 'run_id': rid, 'evaluations': [], 'warnings': []}
        if selected['source'] == 'fixture':
            return result
        run = Path(selected['run_path']).resolve()
        directory = run / 'evaluations'
        if not directory.is_dir():
            return result
        if directory.resolve().parent != run:
            result['warnings'].append('评估目录不在所选记录中，未读取。')
            return result
        for path in directory.glob('model_*.json'):
            if not re.fullmatch(r'model_\d+\.json', path.name):
                continue
            try:
                if path.resolve().parent != directory.resolve():
                    raise ValueError('报告文件指向其他目录')
                result['evaluations'].append(self.report(path, run))
            except (OSError, ValueError, TypeError, KeyError, UnicodeError) as exc:
                result['warnings'].append(f'{path.name}：{str(exc)[:160]}')
        result['evaluations'].sort(key=lambda item: (item['completed_at'], item['iteration']), reverse=True)
        return result
