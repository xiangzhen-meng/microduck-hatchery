"""Read an explicitly selected run with existing shared dependencies."""
import argparse, json, math
from pathlib import Path
p = argparse.ArgumentParser()
p.add_argument('--run', required=True)
a = p.parse_args()
directory = Path(a.run)
m={}
result = {'effective_config': {}, 'metrics': [], 'history': [], 'warnings': [], 'policy_name': None, 'task_id': None, 'run_state': 'unknown', 'last_metric_at': None, 'iteration': {}}
from log_discovery import event_log_storage
result.update(event_log_storage(directory))
manifest = directory / 'manifest.json'
if manifest.exists():
    try:
        if manifest.stat().st_size > 1024 * 1024:
            raise ValueError('manifest 超过 1 MB')
        m = json.loads(manifest.read_text())
        if not isinstance(m, dict):
            raise ValueError('manifest 应为对象')
        result['task_id'] = m.get('task_id') if isinstance(m.get('task_id'), str) else None
        result['policy_name'] = m.get('policy_name') if isinstance(m.get('policy_name'), str) else None
        if m.get('run_state') in ('unknown', 'starting', 'running', 'completed', 'failed', 'stopped'):
            result['run_state'] = m['run_state']
        it = m.get('iteration', {})
        if isinstance(it, dict) and it.get('counter_kind') == 'zero_based_absolute':
            if type(it.get('start_index')) is int and it['start_index'] >= 0:
                result['iteration']['start_index'] = it['start_index']
            if type(it.get('planned_this_run')) is int and it['planned_this_run'] > 0:
                result['iteration']['planned_this_run'] = it['planned_this_run']
    except (ValueError, OSError, UnicodeError) as exc:
        m = {}
        result['warnings'].append('manifest 无法读取：' + str(exc)[:200])
from run_config import read_config
values,sources,weights,warnings=read_config(directory,m)
result['effective_config']=values
result['config_sources']=sources
result['reward_weights']=weights
result['warnings'].extend(warnings)
result['policy_name']=result['policy_name'] or values.get('agent.run_name')
from environment_description import describe_environment
result['environment']=describe_environment(values,sources)
try:
    from scalar_reader import create_scalar_reader
    readers = globals().get('READER_CACHE')
    key = str(directory.resolve())
    reader = readers.get(key) if readers is not None else None
    if reader is None:
        reader = create_scalar_reader(key)
        if readers is not None:
            readers[key] = reader
            while len(readers) > 4:
                _, removed = readers.popitem(last=False)
                if hasattr(removed, 'close'):
                    removed.close()
    if readers is not None:
        readers.move_to_end(key)
    reader.Reload()
    tags = reader.Tags().get('scalars', [])
    desired = ['Train/mean_reward', 'Train/mean_episode_length', 'Loss/learning_rate', 'Perf/total_fps'] + [x for x in tags if x.startswith(('Episode_Reward/','RewardWeight/','Metrics/','Curriculum/','Episode_Termination/'))]
    for tag in desired:
        if tag not in tags:
            continue
        events = reader.Scalars(tag)
        if not events:
            continue
        e = events[-1]
        value = float(e.value)
        result['metrics'].append({'tag': tag, 'value': value if math.isfinite(value) else None, 'step': e.step, 'wall_time': e.wall_time, 'quality': 'valid' if math.isfinite(value) else 'invalid'})
        if tag == 'Train/mean_reward':
            result['history'] = [{'step': x.step, 'value': x.value if math.isfinite(x.value) else None, 'wall_time': x.wall_time} for x in events[-120:]]
    if result['metrics']:
        result['last_metric_at'] = max((x['wall_time'] for x in result['metrics']))
    from training_timing import timing_from_events
    scalar = lambda tag: reader.Scalars(tag) if tag in tags else []
    result['training_timing'] = timing_from_events(scalar('Perf/collection_time'), scalar('Perf/learning_time'), scalar('Train/mean_reward'))
    timing = result['training_timing']
    if timing.get('seconds_per_iteration') is not None:
        # Existing snapshot transports preserve metric metadata. This derived
        # scalar also lets a newer page read timing without interrupting a 3D
        # session held by an HTTP process started before the queue extension.
        result['metrics'].append({'tag': 'Perf/iteration_time', 'value': timing['seconds_per_iteration'],
                                  'step': timing['step'], 'wall_time': timing['observed_at'], 'quality': 'valid',
                                  'derivation': timing['source'], 'training_timing': timing})
except (ImportError, OSError, ValueError) as exc:
    result['warnings'].append('TensorBoard 数据暂不可用：' + str(exc)[:200])
result['current_reward_weights']={x['tag'].split('/',1)[1]:x['value'] for x in result['metrics'] if x['tag'].startswith('RewardWeight/') and x['quality']=='valid'}
print('__RL_UI_JSON__' + json.dumps(result, ensure_ascii=False, allow_nan=False))
