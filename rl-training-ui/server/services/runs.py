import json, math, time, threading
from datetime import datetime, timezone
from pathlib import Path
from adapters.runtime import probe
from adapters.log_discovery import discover, describe
from server.domain import ApiError

def iso(t=None):
    return datetime.fromtimestamp(time.time() if t is None else t, timezone.utc).isoformat()

class RunService:

    def __init__(self, workspaces, catalog):
        self.workspaces, self.catalog = (workspaces, catalog)
        self.started = time.time()
        self.cache = {}
        self.discovery_cache = {}
        self.repository = workspaces.repository
        self.lock = threading.RLock()
        self.discovery_locks = {}
        self.snapshot_locks = {}

    def resource_lock(self, collection, key):
        with self.lock:
            return collection.setdefault(key, threading.RLock())

    def discovery(self, wid, refresh=False):
        w = self.workspaces.get(wid)
        entries = self.repository.read('run_registry', {}).get(wid, {})
        roots = w['logs_roots'] + w.get('discovered_logs_roots', [])
        imported = [x['run_path'] for x in entries.values() if x.get('imported')]
        signature = json.dumps([roots, imported], sort_keys=True)
        with self.resource_lock(self.discovery_locks, wid):
            cached = self.discovery_cache.get(wid)
            if refresh or not cached or cached[1] != signature or time.monotonic() - cached[0] >= 10:
                if w['source'] == 'fixture':
                    data = {'runs': self.fixture_runs(), 'warnings': [], 'checked_directories': 0, 'limits': {}}
                else:
                    data = discover(roots, imported)
                cached = (time.monotonic(), signature, data)
                self.discovery_cache[wid] = cached
            data = cached[2]
        return dict(data, workspace_id=wid, roots=roots, scanned_at=iso(time.time() - max(0, time.monotonic() - cached[0])))

    def fixture_runs(self):
        return [{'run_id': 'run-' + str(i) + ('-baseline' if baseline else '-current'),
                 'task_id': t['task_id'], 'task_id_source': 'fixture',
                 'title': '基线实验 · v1' if baseline else '当前实验 · v2',
                 'source': 'fixture', 'run_state': 'completed' if baseline else 'running',
                 'run_path': '演示数据 / ' + t['fields'][0]['default_value'], 'baseline': baseline}
                for i, t in enumerate(self.catalog.fixture) for baseline in (False, True)]

    def list(self, wid, include_removed=False, refresh=False):
        data = self.discovery(wid, refresh)
        entries = self.repository.read('run_registry', {}).get(wid, {})
        runs = []
        for original in data['runs']:
            run = dict(original)
            entry = entries.get(run['run_id'], {})
            run['removed'] = entry.get('removed', False)
            if run['removed'] and not include_removed:
                continue
            if entry.get('title'):
                run['title'] = entry['title']
            if not run['task_id'] and entry.get('task_id'):
                run['task_id'] = entry['task_id']
                run['task_id_source'] = 'ui_mapping'
            run['registration_source'] = 'manual' if entry.get('imported') else 'discovered'
            runs.append(run)
        return runs

    def register(self, wid, data):
        workspace = self.workspaces.get(wid)
        if workspace['source'] == 'fixture':
            raise ApiError(422, 'fixture_readonly', '请先添加个人工作区，再登记真实日志')
        raw = data.get('run_path')
        if not isinstance(raw, str) or not Path(raw).is_absolute() or not Path(raw).is_dir():
            raise ApiError(422, 'invalid_run_path', '请选择已有记录的服务器绝对目录')
        run, _, _ = describe(raw)
        if not run:
            raise ApiError(422, 'invalid_run_path', '该目录没有 TensorBoard 事件、params/agent.yaml、模型或任务 manifest')
        task = data.get('task_id') or None
        if task and task not in [x['task_id'] for x in self.catalog.list(wid)['tasks']]:
            raise ApiError(404, 'task_missing', '任务未注册')
        if run['task_id'] and task and run['task_id'] != task:
            raise ApiError(422, 'task_mismatch', '任务 ID 与原始 manifest 不一致，不能覆盖原始记录')
        title = data.get('title', '')
        if not isinstance(title, str) or len(title) > 200:
            raise ApiError(422, 'invalid_title', '记录名称最多 200 个字符')
        with self.repository.lock:
            registry = self.repository.read('run_registry', {})
            entries = registry.setdefault(wid, {})
            entries[run['run_id']] = {'run_path': run['run_path'], 'imported': True,
                                      'removed': False, 'task_id': task, 'title': title}
            self.repository.write('run_registry', registry)
        return self.get(wid, run['run_id'])

    def set_removed(self, wid, rid, removed):
        run = next((x for x in self.list(wid, True) if x['run_id'] == rid), None)
        if not run:
            raise ApiError(404, 'run_missing', '训练记录不存在')
        with self.repository.lock:
            registry = self.repository.read('run_registry', {})
            entry = registry.setdefault(wid, {}).setdefault(rid, {'run_path': run['run_path']})
            entry['removed'] = removed
            self.repository.write('run_registry', registry)
        return {'run_id': rid, 'removed': removed, 'files_preserved': True}

    def get(self, wid, rid):
        for run in self.list(wid):
            if run['run_id'] == rid:
                return run
        raise ApiError(404, 'run_missing', '训练记录不存在')

    def snapshot(self, wid, rid):
        run = self.get(wid, rid)
        w = self.workspaces.get(wid)
        if w['source'] == 'fixture':
            return self.demo_snapshot(wid, run)
        key = (wid, rid)
        with self.resource_lock(self.snapshot_locks, key):
            cached = self.cache.get(key)
            if not cached or time.monotonic() - cached[0] > 5:
                data = probe(w, 'log_probe.py', ['--run', run['run_path']])
                cached = (time.monotonic(), data, iso())
                self.cache[key] = cached
            data = cached[1]
        observed = cached[2]
        latest = data['last_metric_at']
        metrics = [dict(x, source_timestamp=iso(x['wall_time']), observed_at=observed) for x in data['metrics']]
        reward = next((x for x in metrics if x['tag'] == 'Train/mean_reward'), None)
        iteration = data.get('iteration', {})
        start = iteration.get('start_index')
        planned = iteration.get('planned_this_run') or data['effective_config'].get('agent.max_iterations')
        raw = reward['step'] if reward else None
        completed = max(0, raw - start + 1) if raw is not None and start is not None else None
        return {'log_size_bytes': data.get('log_size_bytes'), 'log_file_count': data.get('log_file_count'), 'workspace_id': wid, 'run_id': rid, 'task_id': data['task_id'] or run['task_id'], 'policy_name': data['policy_name'], 'source': 'tensorboard', 'run_state': data['run_state'], 'connection_state': 'connected', 'server_time': observed, 'last_metric_at': iso(latest) if latest else None, 'iteration': {'raw_index': raw, 'start_index': start, 'completed_this_run': completed, 'planned_this_run': planned}, 'metrics': metrics, 'history': data['history'], 'training_timing': data.get('training_timing'), 'effective_config': data['effective_config'], 'reward_weights': data.get('reward_weights', {}), 'current_reward_weights': data.get('current_reward_weights', {}), 'config_sources': data.get('config_sources', {}), 'environment': data.get('environment'), 'observations': (data['warnings'] + run.get('warnings', [])) or ['指标来自现有 TensorBoard 事件。没有生命周期记录时，训练状态保持未知。'], 'checkpoint': self.checkpoint(run['run_path']), 'course': None, 'run_path': run['run_path']}

    def checkpoint(self, path):
        items = sorted(Path(path).glob('model_*.pt'), key=lambda p: p.stat().st_mtime, reverse=True)
        return items[0].name if items else None

    def demo_snapshot(self, wid, run):
        baseline = run['baseline']
        tick = max(0, int((time.time() - self.started) // 2))
        step = 4999 if baseline else min(4999, 1249 + tick * 8)
        at = iso(self.started if baseline else self.started + tick * 2)
        cfg = self.catalog.config(wid, run['task_id'])

        def curve(x, base=False):
            return (45 if base else 50) * (1 - math.exp(-x / 480)) + 1.5 * math.sin(x / 110) + 0.5 * math.sin(x / 17)
        history = [{'step': max(0, step - 1100) + i * (step - max(0, step - 1100)) / 119, 'value': curve(max(0, step - 1100) + i * (step - max(0, step - 1100)) / 119, baseline)} for i in range(120)]
        history[-1]['step'] = step
        reward = curve(step, baseline)
        error = 0.087 if baseline else 0.061 + 0.002 * math.sin(tick / 9)
        pairs = [('Train/mean_reward', reward), ('Metrics/velocity_error' if 'Velocity' in cfg['task_id'] else 'Metrics/task_progress', error if 'Velocity' in cfg['task_id'] else 0.72 + 0.01 * math.sin(tick / 9)), ('Train/mean_episode_length', 985 + 7 * math.sin(tick / 15)), ('Loss/learning_rate', 0.00025), ('Perf/total_fps', 128000 + 1000 * math.sin(tick / 13))]
        metrics = [{'tag': tag, 'value': value, 'quality': 'valid', 'source_timestamp': at, 'observed_at': at, 'step': step} for tag, value in pairs]
        weights = {}
        for r in cfg['rewards']:
            value = r['current_value'] * (1 + 0.015 * math.sin(tick / 12))
            metrics.append({'tag': 'Episode_Reward/' + r['name'], 'value': value, 'quality': 'valid', 'source_timestamp': at, 'observed_at': at, 'step': step})
            weights[r['name']] = r['weight']
        values = {x['path']: x['default_value'] for x in cfg['fields']}
        if baseline:
            values['agent.run_name'] = values['agent.run_name'].replace('v2', 'v1')
            values['agent.algorithm.entropy_coef'] = 0.005
        return {'workspace_id': wid, 'run_id': run['run_id'], 'task_id': cfg['task_id'], 'policy_name': values['agent.run_name'], 'source': 'fixture', 'run_state': 'completed' if baseline or step == 4999 else 'running', 'connection_state': 'connected', 'server_time': iso(), 'last_metric_at': at, 'iteration': {'raw_index': step, 'start_index': 0, 'completed_this_run': step + 1, 'planned_this_run': 5000}, 'metrics': metrics, 'history': history, 'effective_config': values, 'reward_weights': weights, 'observations': ['示例：本次熵系数 0.01，基线为 0.005；其余主要参数一致。', '示例：速度误差可作为行为依据，与总奖励一起观察。', '实际学习率由自适应调度更新，和初始学习率分开展示。'], 'checkpoint': 'model_' + str(step // 250 * 250) + '.pt', 'course': '动作平滑 · 阶段 2（样例）', 'run_path': run['run_path']}
