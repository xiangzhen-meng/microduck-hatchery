"""Positive UI walkthrough using an existing local WebDriver, without Selenium."""
import argparse, atexit, base64, json, sys, threading, time, urllib.request
from pathlib import Path
p = argparse.ArgumentParser()
p.add_argument('--session', required=True)
p.add_argument('--driver', default='http://127.0.0.1:5181')
p.add_argument('--url', default='http://127.0.0.1:5180')
p.add_argument('--output-dir', required=True)
p.add_argument('--isolated-fixture', action='store_true')
args = p.parse_args()
out = Path(args.output_dir).resolve()
root = Path(__file__).resolve().parents[1]
if out == root or root in out.parents:
    raise SystemExit('浏览器输出必须在工作区外')
out.mkdir(parents=True, exist_ok=True)
if args.isolated_fixture:
    sys.path.insert(0, str(root))
    from server.app import make_services
    from server.routing import StudioServer
    fixture_server = StudioServer(('127.0.0.1', 0), make_services('fixture', out / 'ui-state'), root / 'web')
    threading.Thread(target=fixture_server.serve_forever, daemon=True).start()
    atexit.register(fixture_server.server_close)
    atexit.register(fixture_server.shutdown)
    args.url = f'http://127.0.0.1:{fixture_server.server_port}/'
base = args.driver + '/session/' + args.session

def call(path, data=None, method=None):
    req = urllib.request.Request(base + path, data=json.dumps(data).encode() if data is not None else None, headers={'Content-Type': 'application/json'}, method=method or ('POST' if data is not None else 'GET'))
    with urllib.request.urlopen(req, timeout=35) as r:
        return json.load(r)['value']

def js(script):
    return call('/execute/sync', {'script': script, 'args': []})

def wait(script, timeout=15):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = js(script)
        if value:
            return value
        time.sleep(0.2)
    raise AssertionError('浏览器条件超时：' + script)

def click(selector):
    js('document.querySelector(' + json.dumps(selector) + ').click()')

def set_value(selector, value, event='input'):
    js('const e=document.querySelector(' + json.dumps(selector) + ');e.value=' + json.dumps(value) + ';e.dispatchEvent(new Event(' + json.dumps(event) + ',{bubbles:true}));')

def shot(name):
    data = call('/screenshot')
    (out / name).write_bytes(base64.b64decode(data))
call('/window/rect', {'width': 1440, 'height': 1380})
call('/url', {'url': args.url})
wait("return document.querySelector('#metric-reward')?.textContent !== '—' && !!document.querySelector('#metric-reward')")
call('/execute/async', {'script': 'const done=arguments[arguments.length-1];document.fonts.ready.then(()=>done(true));', 'args': []})
js("window.__uiErrors=[];window.addEventListener('error',e=>window.__uiErrors.push(e.message));window.addEventListener('unhandledrejection',e=>window.__uiErrors.push(String(e.reason)))")
assert '2 次记录' in js("return document.querySelector('#task-select option:checked').textContent")
shot('desktop.png')
start = js("return document.querySelector('#progress-numbers').textContent")
wait("return document.querySelector('#progress-numbers').textContent !== " + json.dumps(start), 6)
click('[data-action="pause"]')
paused = js("return document.querySelector('#progress-numbers').textContent")
time.sleep(2.5)
assert js("return document.querySelector('#progress-numbers').textContent") == paused
click('[data-action="pause"]')
wait("return document.querySelector('#progress-numbers').textContent !== " + json.dumps(paused), 5)
click('[data-nav="drafts"]')
wait("return !!document.querySelector('[data-path=\"agent.algorithm.entropy_coef\"]')")
assert js("return document.querySelector('[data-change-path=\"agent.algorithm.entropy_coef\"] .change-badge').textContent") == '默认'
set_value('[data-path="agent.algorithm.entropy_coef"]', '0.015')
set_value('[data-path="env.rewards.action_rate_l2.weight"]', '-0.2')
set_value('#notes', '验证：先观察主任务进展，下一次仅增加平滑项并记录熵系数差异。')
assert js("return document.querySelector('#diff-count').textContent") == '2 项修改'
assert js("return document.querySelector('[data-change-path=\"agent.algorithm.entropy_coef\"] .change-badge').textContent") == '已改 · 待保存'
click('[data-restore-path="agent.algorithm.entropy_coef"]')
assert js("return document.querySelector('[data-path=\"agent.algorithm.entropy_coef\"]').value") == '0.01'
assert js("return document.querySelector('#diff-count').textContent") == '1 项修改'
set_value('[data-path="agent.algorithm.entropy_coef"]', '0.015')
shot('parameter-markers.png')
click('[data-action="save-draft"]')
wait("return document.querySelector('#saved-indicator').textContent.startsWith('已保存')")
assert js("return document.querySelector('[data-change-path=\"agent.algorithm.entropy_coef\"] .change-badge').textContent") == '已改 · 已保存'
click('[data-restore-path="agent.algorithm.entropy_coef"]')
assert js("return document.querySelector('[data-change-path=\"agent.algorithm.entropy_coef\"] .change-badge').textContent") == '默认 · 待保存'
set_value('[data-path="agent.algorithm.entropy_coef"]', '0.015')
assert js("return document.querySelector('[data-change-path=\"agent.algorithm.entropy_coef\"] .change-badge').textContent") == '已改 · 已保存'
click('[data-action="reset-rewards"]')
assert js("return document.querySelector('[data-path=\"agent.algorithm.entropy_coef\"]').value") == '0.015'
set_value('[data-path="env.rewards.action_rate_l2.weight"]', '-0.2')
click('[data-nav="history"]')
wait('return document.querySelectorAll(\'[data-action="load-draft"]\').length>0')
click('[data-action="load-draft"]')
wait("return document.querySelector('#notes')?.value.includes('下一次仅增加平滑项')")
assert js('return document.querySelector(\'[data-path="agent.algorithm.entropy_coef"]\').value') == '0.015'
click('[data-nav="overview"]')
wait("return !!document.querySelector('#metric-reward')")
set_value('#task-select', 'Mjlab-StandUp-Flat-MicroDuck', 'change')
wait("return document.querySelector('.task-id')?.textContent === 'Mjlab-StandUp-Flat-MicroDuck'")
wait("return document.querySelectorAll('.reward-table tbody tr').length === 3")
set_value('#task-select', 'Mjlab-Velocity-Flat-MicroDuck', 'change')
wait("return document.querySelector('.task-id')?.textContent === 'Mjlab-Velocity-Flat-MicroDuck'")
click('[data-action="add-workspace"]')
assert js("return document.querySelector('#workspace-dialog').open")
click('#workspace-dialog [data-action="close-dialog"]')
call('/window/rect', {'width': 390, 'height': 1000})
time.sleep(0.4)
shot('mobile.png')
mobile = js('return {viewport:innerWidth,document:document.documentElement.scrollWidth}')
assert mobile['document'] <= mobile['viewport'], mobile
assert js('return window.__uiErrors') == [], js('return window.__uiErrors')
result = {'passed': True, 'checks': ['initial_render', 'fonts', 'live_updates', 'pause_resume', 'hyperparameter_reward_diff', 'default_pending_saved_indicators', 'per_field_restore', 'reward_restore_preserves_hyperparameters', 'task_record_counts', 'draft_save_load', 'history', 'task_switch', 'workspace_dialog', 'mobile_no_page_overflow', 'no_runtime_errors'], 'mobile': mobile, 'screenshots': [str(out / 'desktop.png'), str(out / 'mobile.png')]}
(out / 'browser-result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
print(json.dumps(result, ensure_ascii=False))
