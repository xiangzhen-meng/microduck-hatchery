"""Positive browser integration with temporary CPU fixtures, never a real trainer."""
import argparse
import base64
import copy
import json
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server.app import make_services
from server.routing import StudioServer
from adapters.log_discovery import identity

p = argparse.ArgumentParser()
p.add_argument('--session', required=True)
p.add_argument('--driver', default='http://127.0.0.1:5181')
p.add_argument('--output-dir', required=True)
a = p.parse_args()
out = Path(a.output_dir).resolve()
if out == ROOT or ROOT in out.parents:
    p.error('测试输出必须在工作区外')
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
        if js(script):
            return
        time.sleep(0.2)
    raise AssertionError('浏览器条件超时：' + script)


def click(selector):
    js('document.querySelector(' + json.dumps(selector) + ').click()')


def value(selector, content, event='input'):
    js('const e=document.querySelector(' + json.dumps(selector) + ');e.value=' + json.dumps(content) +
       ';e.dispatchEvent(new Event(' + json.dumps(event) + ',{bubbles:true}));')


def screenshot(name):
    (out / name).write_bytes(base64.b64decode(call('/screenshot')))


def count(task, expected):
    wait('return document.querySelector(' + json.dumps('#task-select option[value="' + task + '"]') +
         ')?.textContent.endsWith(' + json.dumps(str(expected) + ' 次记录') + ')')


def run_fixture(directory, task=None):
    (directory / 'params').mkdir(parents=True)
    (directory / 'params/agent.yaml').write_text('run_name: cpu_fixture\nexperiment_name: fixture\n')
    if task:
        (directory / 'manifest.json').write_text(json.dumps({'task_id': task, 'policy_name': directory.name}))


with tempfile.TemporaryDirectory(prefix='rl-ui-browser-management-') as temporary:
    fixtures = Path(temporary)
    source = fixtures / 'personal-source'
    (source / 'src/mjlab_microduck').mkdir(parents=True)
    marker = source / 'src/mjlab_microduck/keep.py'
    marker.write_text('fixture_only = True\n')
    velocity = 'Mjlab-Velocity-Flat-MicroDuck'
    kick = 'Mjlab-BallKick-Flat-MicroDuck'
    stand = 'Mjlab-StandUp-Flat-MicroDuck'
    identified = source / 'logs/rsl_rl/fixture/identified'
    old = source / 'logs/rsl_rl/fixture/old-unclassified'
    imported = fixtures / 'external-record'
    extra_root = fixtures / 'extra-logs'
    run_fixture(identified, velocity)
    run_fixture(old)
    run_fixture(imported, kick)
    run_fixture(extra_root / 'stand-record', stand)
    before = {str(file.relative_to(fixtures)): file.read_bytes() for file in fixtures.rglob('*') if file.is_file()}
    services = make_services('fixture', fixtures / 'ui-state')
    workspace = services['workspaces'].add({'name': 'CPU 样例工作区', 'repo_path': str(source)})
    wid = workspace['workspace_id']
    # Dependency injection isolates browser management from real registry/metric probes.
    catalog = services['catalog']
    catalog.cache[(wid, 'catalog')] = {'tasks': [{'task_id': t['task_id'], 'title': t['title']} for t in catalog.fixture], 'catalog_revision': 'cpu-browser-fixture'}
    for task in catalog.fixture:
        config = copy.deepcopy(task)
        config['source'] = 'fixture'
        config['source_notice'] = '临时 CPU 浏览器验证样例；没有训练、仿真或策略评估。'
        catalog.cache[(wid, task['task_id'])] = config
    runs = services['runs']
    original_snapshot = runs.snapshot

    def fixture_snapshot(workspace_id, run_id):
        if workspace_id != wid:
            return original_snapshot(workspace_id, run_id)
        run = runs.get(workspace_id, run_id)
        data = runs.demo_snapshot(workspace_id, dict(run, task_id=run['task_id'] or velocity))
        data['task_id'] = run['task_id']
        return data

    runs.snapshot = fixture_snapshot
    server = StudioServer(('127.0.0.1', 0), services, ROOT / 'web')
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        call('/window/rect', {'width': 1440, 'height': 1500})
        call('/url', {'url': f'http://127.0.0.1:{server.server_port}/'})
        wait("return !!document.querySelector('#task-select')")
        js("window.__uiErrors=[];window.__confirmMessages=[];window.confirm=message=>{window.__confirmMessages.push(message);return true};window.addEventListener('error',e=>window.__uiErrors.push(e.message));window.addEventListener('unhandledrejection',e=>window.__uiErrors.push(String(e.reason)))")
        value('#workspace-select', wid, 'change')
        wait("return !!document.querySelector('#task-select') && document.querySelector('#workspace-select').value === " + json.dumps(wid))
        count(velocity, 1)
        count(stand, 0)
        assert '1 条日志未归属任务' in js("return document.querySelector('#unknown-run-count').textContent")
        click('[data-nav="history"]')
        wait("return document.querySelectorAll('[data-action=classify-run]').length === 2")
        click('[data-action="classify-run"][data-run="' + identity(old) + '"]')
        click('#run-form .select-trigger')
        wait("return document.querySelector('#run-dialog .select-menu')?.matches(':popover-open')")
        screenshot('dialog-dropdown.png')
        click('#run-dialog .select-menu [data-option="1"]')
        assert js("return document.querySelector('#run-form [name=task_id]').value") == velocity
        click('#run-form [type=submit]')
        wait("return !document.querySelector('#run-dialog').open && document.querySelector('.discovery-panel').textContent.includes('2 次记录') && !document.querySelector('.discovery-panel').textContent.includes('未归类')")
        click('[data-action="import-run"]')
        value('#run-form [name=run_path]', str(imported))
        value('#run-form [name=task_id]', kick, 'change')
        value('#run-form [name=title]', '踢球 · 手动登记 CPU 样例')
        click('#run-form [type=submit]')
        wait("return !document.querySelector('#run-dialog').open && document.querySelector('.discovery-panel').textContent.includes('3 次记录')")
        click('[data-nav="overview"]')
        count(velocity, 2)
        count(kick, 1)
        click('[data-nav="history"]')
        wait("return !!document.querySelector('[data-action=remove-run][data-run=\"" + identity(imported) + "\"]')")
        click('[data-action="remove-run"][data-run="' + identity(imported) + '"]')
        wait("return document.querySelector('.discovery-panel').textContent.includes('2 次记录')")
        click('[data-action="refresh-runs"]')
        wait("return document.querySelector('.discovery-panel').textContent.includes('2 次记录')")
        click('[data-action="toggle-removed"]')
        wait("return !!document.querySelector('[data-action=restore-run]')")
        click('[data-action="restore-run"][data-run="' + identity(imported) + '"]')
        wait("return document.querySelector('.discovery-panel').textContent.includes('3 次记录')")
        screenshot('record-management.png')
        click('[data-nav="workspaces"]')
        click('[data-action="edit-workspace"][data-workspace="' + wid + '"]')
        value('#workspace-form [name=name]', 'CPU 样例 · 已更新')
        value('#workspace-form [name=logs_roots]', str(extra_root))
        click('#workspace-form [type=submit]')
        wait("return !document.querySelector('#workspace-dialog').open && document.querySelector('#view').textContent.includes('CPU 样例 · 已更新')")
        click('[data-nav="overview"]')
        count(velocity, 2)
        count(kick, 1)
        count(stand, 1)
        click('[data-nav="drafts"]')
        value('[data-path="agent.algorithm.entropy_coef"]', '0.016')
        click('[data-action="save-draft"]')
        wait("return document.querySelector('#saved-indicator').textContent.startsWith('已保存')")
        click('[data-nav="history"]')
        wait("return document.querySelectorAll('[data-action=remove-draft]').length === 1")
        click('[data-action="remove-draft"]')
        wait("return document.querySelectorAll('[data-action=remove-draft]').length === 0")
        assert services['drafts'].list(wid) == []
        click('[data-nav="workspaces"]')
        new_source = fixtures / 'new-personal-source'
        (new_source / 'src/mjlab_microduck').mkdir(parents=True)
        click('[data-action="add-workspace"]')
        value('#workspace-form [name=name]', '新建 CPU 登记')
        value('#workspace-form [name=repo_path]', str(new_source))
        click('#workspace-form [type=submit]')
        wait("return !document.querySelector('#workspace-dialog').open && document.querySelector('#view').textContent.includes('新建 CPU 登记')")
        new_id = next(w['workspace_id'] for w in services['workspaces'].list() if w['repo_path'] == str(new_source))
        click('[data-action="remove-workspace"][data-workspace="' + new_id + '"]')
        wait("return !document.querySelector('#view').textContent.includes('新建 CPU 登记')")
        assert new_source.is_dir()
        assert marker.read_text() == 'fixture_only = True\n'
        for name, content in before.items():
            assert (fixtures / name).read_bytes() == content, name
        screenshot('workspace-management.png')
        click('[data-nav="overview"]')
        count(velocity, 2)
        count(kick, 1)
        count(stand, 1)
        assert js('return window.__uiErrors') == [], js('return window.__uiErrors')
        assert all('保留' in message or '草稿' in message for message in js('return window.__confirmMessages'))
        result = {'passed': True, 'fixture_only': True, 'checks': ['auto_discovery', 'unknown_task_mapping', 'manual_import', 'task_count_updates', 'remove_persists_after_rescan', 'restore_record', 'edit_logs_root', 'draft_delete', 'workspace_add_edit_remove', 'original_files_preserved', 'no_runtime_errors']}
        (out / 'management-result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
        print(json.dumps(result, ensure_ascii=False))
    finally:
        call('/url', {'url': 'about:blank'})
        server.shutdown()
        server.server_close()
        thread.join()
