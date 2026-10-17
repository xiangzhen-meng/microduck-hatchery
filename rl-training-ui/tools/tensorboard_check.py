"""Generate a tiny CPU-only event fixture and verify the real read adapter."""
import argparse, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
p = argparse.ArgumentParser()
p.add_argument('--fixture-run', required=True)
p.add_argument('--phase', choices=['write', 'read'], required=True)
p.add_argument('--workspace')
p.add_argument('--output-dir')
p.add_argument('--standard-manifest', action='store_true')
a = p.parse_args()
run = Path(a.fixture_run)
if a.phase == 'write':
    from tensorboard.summary.writer.event_file_writer import EventFileWriter
    from tensorboard.compat.proto.event_pb2 import Event
    from tensorboard.compat.proto.summary_pb2 import Summary
    import time
    run.mkdir(parents=True, exist_ok=True)
    (run / 'params').mkdir(exist_ok=True)
    (run / 'params/agent.yaml').write_text('run_name: cpu_event_fixture\nmax_iterations: 5\nalgorithm:\n  learning_rate: 0.001\n')
    if a.standard_manifest:
        from integration.run_manifest import begin_run, mark_state
        record = begin_run(run, task_id='Fixture-CPU-Only', policy_name='cpu_event_fixture',
                           experiment_name='cpu_fixture', algorithm='PPO', effective_config={'agent': {'max_iterations': 5}},
                           start_index=0, planned_iterations=5)
        mark_state(run, record['run_id'], 'completed')
    else:
        (run / 'manifest.json').write_text(json.dumps({'task_id': 'Fixture-CPU-Only', 'policy_name': 'cpu_event_fixture', 'run_state': 'completed'}))
    writer = EventFileWriter(str(run))
    for step in range(5):
        writer.add_event(Event(wall_time=time.time(), step=step, summary=Summary(value=[Summary.Value(tag='Train/mean_reward', simple_value=step + 0.5), Summary.Value(tag='Loss/learning_rate', simple_value=0.001)])))
    writer.flush()
    writer.close()
    print('已写入 5 个 CPU 样例事件，无训练或仿真。')
else:
    from server.app import make_services
    services = make_services('readonly', Path(a.output_dir) / 'state')
    w = services['workspaces'].add({'name': '临时 CPU 事件验证', 'repo_path': a.workspace, 'logs_roots': [str(run)]})
    entries = services['runs'].list(w['workspace_id'])
    assert len(entries) == 1
    snapshot = services['events'].snapshot(w['workspace_id'], entries[0]['run_id'])
    reward = next((x for x in snapshot['metrics'] if x['tag'] == 'Train/mean_reward'))
    assert reward['value'] == 4.5 and reward['step'] == 4
    assert snapshot['policy_name'] == 'cpu_event_fixture' and snapshot['run_state'] == 'completed'
    expected_completed = 5 if a.standard_manifest else None
    assert snapshot['iteration']['completed_this_run'] == expected_completed
    result = {'passed': True, 'scalar_value': reward['value'], 'raw_index': reward['step'], 'run_state': snapshot['run_state'], 'completed_this_run': expected_completed}
    (Path(a.output_dir) / 'tensorboard-result.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
