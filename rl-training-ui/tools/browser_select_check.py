"""Themed dropdown keyboard, visual and lifecycle checks using CPU fixtures."""
import argparse
import base64
import json
import sys
import threading
import time
import urllib.request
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
if out == ROOT or ROOT in out.parents:
    p.error('浏览器输出必须在工作区外')
out.mkdir(parents=True, exist_ok=True)
base = a.driver + '/session/' + a.session


def call(path, data=None, method=None):
    request = urllib.request.Request(base + path, data=json.dumps(data).encode() if data is not None else None,
                                    headers={'Content-Type': 'application/json'}, method=method or ('POST' if data is not None else 'GET'))
    with urllib.request.urlopen(request, timeout=35) as response:
        return json.load(response)['value']


def js(script):
    return call('/execute/sync', {'script': script, 'args': []})


def wait(script, timeout=15):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if js(script): return
        time.sleep(0.2)
    raise AssertionError('浏览器条件超时：' + script)


def click(selector):
    element = call('/element', {'using': 'css selector', 'value': selector})
    call('/element/' + element['element-6066-11e4-a52e-4f735466cecf'] + '/click', {})


def keys(selector, text):
    element = call('/element', {'using': 'css selector', 'value': selector})
    call('/element/' + element['element-6066-11e4-a52e-4f735466cecf'] + '/value', {'text': text})


def screenshot(name):
    (out / name).write_bytes(base64.b64decode(call('/screenshot')))


services = make_services('fixture', out / 'ui-state')
w = dict(services['workspaces'].get('ws-demo'), workspace_id='ws-second-fixture', name='CZQ · 样例')
services['workspaces'].repository.write('workspaces', [w])
server = StudioServer(('127.0.0.1', 0), services, ROOT / 'web')
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
workspace_trigger = '.select-workspace .select-trigger'
task_trigger = '.select-task .select-trigger'
try:
    call('/window/rect', {'width': 1440, 'height': 1380})
    call('/url', {'url': f'http://127.0.0.1:{server.server_port}/'})
    wait("return document.querySelector('.select-task .select-trigger')?.getAttribute('role') === 'combobox' && !!document.querySelector('.task-id')")
    js("window.__uiErrors=[];window.addEventListener('error',e=>window.__uiErrors.push(e.message));window.addEventListener('unhandledrejection',e=>window.__uiErrors.push(String(e.reason)))")
    assert js("return getComputedStyle(document.querySelector('#task-select')).display") == 'none'
    click(workspace_trigger)
    wait("return document.querySelector('.select-workspace .select-trigger').getAttribute('aria-expanded') === 'true'")
    assert js("return document.querySelectorAll('.select-menu:popover-open [role=option]').length") == 2
    screenshot('workspace-dropdown.png')
    click('.select-menu:popover-open [data-option="1"]')
    wait("return document.querySelector('#workspace-select').value === 'ws-second-fixture' && !!document.querySelector('.task-id')")
    keys(workspace_trigger, '\ue011\ue007')
    wait("return document.querySelector('#workspace-select').value === 'ws-demo' && !!document.querySelector('.task-id')")
    click(task_trigger)
    assert js("return document.querySelectorAll('.select-menu:popover-open .select-count').length") == 3
    screenshot('task-dropdown.png')
    click('.select-menu:popover-open [data-option="2"]')
    wait("return document.querySelector('.task-id')?.textContent === 'Mjlab-BallKick-Flat-MicroDuck'")
    keys(task_trigger, '\ue011\ue007')
    wait("return document.querySelector('.task-id')?.textContent === 'Mjlab-Velocity-Flat-MicroDuck'")
    keys(task_trigger, '\ue015\ue007')
    wait("return document.querySelector('.task-id')?.textContent === 'Mjlab-StandUp-Flat-MicroDuck'")
    keys(task_trigger, '\ue010\ue007')
    wait("return document.querySelector('.task-id')?.textContent === 'Mjlab-BallKick-Flat-MicroDuck'")
    keys(task_trigger, ' ')
    assert js("return document.querySelector('.select-task .select-trigger').getAttribute('aria-expanded')") == 'true'
    keys(task_trigger, '\ue00c')
    assert js("return document.querySelector('.select-task .select-trigger').getAttribute('aria-expanded')") == 'false'
    assert js("return document.activeElement.classList.contains('select-trigger')")
    click(task_trigger)
    click('h1')
    assert js("return document.querySelector('.select-task .select-trigger').getAttribute('aria-expanded')") == 'false'
    for _ in range(3):
        keys(task_trigger, '\ue011\ue007')
        wait("return document.querySelector('.task-id')?.textContent === 'Mjlab-Velocity-Flat-MicroDuck'")
        keys(task_trigger, '\ue010\ue007')
        wait("return document.querySelector('.task-id')?.textContent === 'Mjlab-BallKick-Flat-MicroDuck'")
    assert js("return document.querySelectorAll('.select-menu').length") == 3
    keys(task_trigger, '\ue011\ue007')
    wait("return document.querySelector('.task-id')?.textContent === 'Mjlab-Velocity-Flat-MicroDuck'")
    js("document.querySelector('#task-select').options[0].textContent='平地速度跟踪 · 7 次记录'")
    wait("return document.querySelector('.select-task .select-count').textContent === '7 次记录'")
    js("document.querySelector('#task-select').options[0].textContent='平地速度跟踪 · 2 次记录'")
    wait("return document.querySelector('.select-task .select-count').textContent === '2 次记录'")
    js("document.querySelector('#run-select').disabled=true")
    wait("return document.querySelector('.select-run .select-trigger').disabled")
    js("document.querySelector('#run-select').disabled=false")
    wait("return !document.querySelector('.select-run .select-trigger').disabled")
    call('/window/rect', {'width': 390, 'height': 1000})
    click(task_trigger)
    box = js("const r=document.querySelector('.select-menu:popover-open').getBoundingClientRect();return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,width:innerWidth,height:innerHeight,document:document.documentElement.scrollWidth}")
    assert 0 <= box['left'] and box['right'] <= box['width'], box
    assert 0 <= box['top'] and box['bottom'] <= box['height'], box
    assert box['document'] <= box['width'], box
    screenshot('mobile-dropdown.png')
    keys(task_trigger, '\ue00c')
    assert js('return window.__uiErrors') == [], js('return window.__uiErrors')
    result = {'passed': True, 'fixture_only': True, 'checks': ['themed_workspace_task_run_controls', 'task_count_pills', 'mouse_selection', 'keyboard_arrows_home_end_enter_space', 'escape_focus_return', 'outside_click', 'dynamic_count_sync', 'disabled_sync', 'no_menu_leaks_on_task_switch', 'mobile_menu_bounds', 'no_runtime_errors'], 'mobile': box}
    (out / 'select-result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False))
finally:
    call('/url', {'url': 'about:blank'})
    server.shutdown()
    server.server_close()
    thread.join()
