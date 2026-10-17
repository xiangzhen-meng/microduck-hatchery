"""Positive slow-source checks: responsive navigation and strict task/log separation."""
import argparse, base64, copy, json, sys, threading, time, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server.app import make_services
from server.routing import StudioServer
p = argparse.ArgumentParser()
p.add_argument('--session', required=True)
p.add_argument('--driver', default='http://127.0.0.1:5181')
p.add_argument('--output-dir', required=True)
a = p.parse_args()
out = Path(a.output_dir).resolve()
if out == ROOT or ROOT in out.parents: p.error('输出必须在工作区外')
out.mkdir(parents=True, exist_ok=True)
base = a.driver + '/session/' + a.session

def call(path, data=None):
    request = urllib.request.Request(base + path, data=json.dumps(data).encode() if data is not None else None,
                                    headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=35) as response: return json.load(response)['value']

def js(script): return call('/execute/sync', {'script': script, 'args': []})
def click(selector): js('document.querySelector(' + json.dumps(selector) + ').click()')
def value(selector, text):
    js('const e=document.querySelector(' + json.dumps(selector) + ');e.value=' + json.dumps(text) + ';e.dispatchEvent(new Event("change",{bubbles:true}))')
def wait(script, timeout=12):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if js(script): return
        time.sleep(.1)
    raise AssertionError('条件超时：' + script)
def screenshot(name): (out / name).write_bytes(base64.b64decode(call('/screenshot')))

services = make_services('fixture', out / 'state')
catalog, runs = services['catalog'], services['runs']
velocity, stand, kick = [task['task_id'] for task in catalog.fixture]
config_release, config_entered = threading.Event(), threading.Event()
metric_release, metric_entered = threading.Event(), threading.Event()
original_config, original_list, original_snapshot = catalog.config, runs.list, runs.snapshot
first_config = True

def config(wid, tid):
    global first_config
    if first_config:
        first_config = False
        config_entered.set()
        config_release.wait(20)
    return original_config(wid, tid)

def inventory(wid, include_removed=False, refresh=False):
    result = [r for r in original_list(wid, include_removed, refresh) if r['task_id'] != kick]
    return result + [{'run_id': 'run-unclassified', 'task_id': None, 'task_id_source': 'unknown',
                      'run_path': 'CPU 样例 / unclassified', 'policy_name': 'unknown-policy',
                      'title': '未归属日志 CPU 样例', 'source': 'fixture', 'run_state': 'unknown',
                      'baseline': False, 'removed': False}]

def snapshot(wid, rid):
    if rid == 'run-0-current':
        metric_entered.set()
        metric_release.wait(20)
    if rid == 'run-unclassified':
        data = original_snapshot(wid, 'run-0-baseline')
        data.update(run_id=rid, task_id=None, run_path='CPU 样例 / unclassified', policy_name='unknown-policy')
        return data
    data = original_snapshot(wid, rid)
    data['metrics'] = [m for m in data['metrics'] if m['tag'] != 'Episode_Reward/action_rate_l2']
    return data

catalog.config, runs.list, runs.snapshot = config, inventory, snapshot
server = StudioServer(('127.0.0.1', 0), services, ROOT / 'web')
threading.Thread(target=server.serve_forever, daemon=True).start()
try:
    call('/window/rect', {'width':1440,'height':1300})
    call('/url', {'url':f'http://127.0.0.1:{server.server_port}/'})
    wait("return !!document.querySelector('#training-queue-content') && !!document.querySelector('#task-select')")
    assert config_entered.is_set()
    js("window.__errors=[];window.confirm=()=>true;window.addEventListener('error',e=>window.__errors.push(e.message));window.addEventListener('unhandledrejection',e=>window.__errors.push(String(e.reason)))")
    click('[data-nav=history]')
    wait("return document.querySelector('h1')?.textContent === '实验记录'")
    assert js("return document.querySelectorAll('[data-action=open-run]').length") == 5
    click('[data-nav=workspaces]')
    wait("return document.querySelector('h1')?.textContent === '工作区管理'")
    click('[data-nav=drafts]')
    assert '从你的工作区开始' not in js("return document.querySelector('#view').textContent")
    config_release.set()
    wait("return !!document.querySelector('[data-path=\"agent.algorithm.entropy_coef\"]')")
    wait("return document.querySelector('#run-state').textContent.includes('正在读取')")
    assert metric_entered.is_set()
    js("const e=document.querySelector('[data-path=\"agent.algorithm.entropy_coef\"]');e.value='0.02';e.dispatchEvent(new Event('input',{bubbles:true}))")
    assert js("return document.querySelector('#diff-count').textContent") == '1 项修改'
    click('[data-nav=history]')
    click('[data-action=open-run][data-run=run-unclassified]')
    wait("return document.querySelector('#metric-source')?.textContent.includes('不关联任务配置')")
    assert js("return document.querySelectorAll('input[data-path]').length") == 0
    assert js("return document.querySelector('[data-nav=history]').classList.contains('active')")
    screenshot('unclassified-log-detail.png')
    click('[data-nav=overview]')
    wait("return !!document.querySelector('#task-select') && !!document.querySelector('#run-select')")
    assert js("return Array.from(document.querySelector('#run-select').options).map(x=>x.value)") == ['run-0-current','run-0-baseline']
    value('#task-select', stand)
    wait("return document.querySelector('.task-id')?.textContent === " + json.dumps(stand))
    metric_release.set()
    wait("return document.querySelector('#metric-reward')?.textContent !== '—'")
    assert js("return document.querySelector('.task-id').textContent") == stand
    assert js("return document.querySelector('#run-select').value") == 'run-1-current'
    assert js("return document.querySelector('[data-nav=overview]').classList.contains('active')")
    assert 'Train/mean_reward' in js("return document.querySelector('#metric-reward').title")
    assert 'action_rate_l2' not in js("return document.querySelector('#record-rewards').textContent")
    value('#task-select', kick)
    wait("return document.querySelector('#run-select')?.disabled === true && document.querySelector('[data-record-path=\"env.scene.num_envs\"]')?.textContent === '—'")
    assert js("return document.querySelector('#run-select').disabled")
    assert all(x == '—' for x in js("return Array.from(document.querySelectorAll('[id^=metric-].metric-value')).map(e=>e.textContent)"))
    assert all(x == '—' for x in js("return Array.from(document.querySelectorAll('[data-reward-value]')).map(e=>e.textContent)"))
    screenshot('task-without-matching-log.png')
    assert js('return window.__errors') == [], js('return window.__errors')
    result = {'passed':True,'fixture_only':True,'checks':['navigation_during_slow_config','configuration_before_metrics','editing_during_slow_log','unclassified_readonly_summary','exact_task_log_dropdown','late_snapshot_does_not_overwrite_task_or_navigation','missing_metrics_remain_unknown','empty_task_has_no_log_metrics','no_runtime_errors']}
    (out/'browser-loading-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(result,ensure_ascii=False))
finally:
    config_release.set();metric_release.set()
    server.shutdown();server.server_close()
