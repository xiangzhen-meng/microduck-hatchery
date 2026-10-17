"""Tiny CPU events verify worker reuse and incremental updates, outside the workspace."""
import argparse, json, os, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
p = argparse.ArgumentParser()
p.add_argument('--workspace', required=True)
p.add_argument('--output-dir', required=True)
a = p.parse_args()
out = Path(a.output_dir).resolve()
if out == ROOT or ROOT in out.parents: p.error('输出必须放在工作区外')
out.mkdir(parents=True, exist_ok=True)
from tensorboard.summary.writer.event_file_writer import EventFileWriter
from tensorboard.compat.proto.event_pb2 import Event
from tensorboard.compat.proto.summary_pb2 import Summary
from adapters.runtime import probe, close_workers, _workers
run = out / 'cpu-events'
run.mkdir(exist_ok=True)
writer = EventFileWriter(str(run))
workspace = {'repo_path': a.workspace}

def emit(step, value):
    writer.add_event(Event(wall_time=time.time(), step=step, summary=Summary(value=[Summary.Value(tag='Train/mean_reward',simple_value=value)])))
    writer.flush()
try:
    emit(0, 1.5)
    first = probe(workspace, 'log_probe.py', ['--run',str(run)])
    pid = _workers[a.workspace, 'log_probe.py'].process.pid
    assert first['metrics'][0]['value'] == 1.5
    emit(1, 2.5)
    start = time.monotonic()
    second = probe(workspace, 'log_probe.py', ['--run',str(run)])
    elapsed = time.monotonic() - start
    assert second['metrics'][0]['value'] == 2.5 and second['metrics'][0]['step'] == 1
    assert [point['value'] for point in second['history']] == [1.5,2.5]
    assert _workers[a.workspace, 'log_probe.py'].process.pid == pid
    assert second['task_id'] is None and second['effective_config'] == {}
    result = {'passed':True,'cpu_fixture_only':True,'worker_reused':True,'appended_event_visible':True,'no_invented_task_or_config':True,'incremental_seconds':round(elapsed,4)}
    (out/'reader-incremental-result.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result),flush=True)
finally:
    writer.close()
    close_workers()
