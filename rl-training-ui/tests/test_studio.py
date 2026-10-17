import json, tempfile, threading, unittest, urllib.request
from pathlib import Path
from server.app import make_services, ROOT
from server.routing import StudioServer

def check_schema(value, name):
    schema = json.loads((ROOT / 'contracts/schemas' / f'{name}.schema.json').read_text())

    def check(v, s):
        if 'type' in s:
            types = s['type'] if isinstance(s['type'], list) else [s['type']]
            kinds = {'object': isinstance(v, dict), 'array': isinstance(v, list), 'string': isinstance(v, str), 'number': isinstance(v, (int, float)) and (not isinstance(v, bool)), 'integer': isinstance(v, int) and (not isinstance(v, bool)), 'boolean': isinstance(v, bool), 'null': v is None}
            assert any((kinds[t] for t in types)), (v, s)
        if 'enum' in s:
            assert v in s['enum']
        if 'const' in s:
            assert v == s['const']
        if isinstance(v, dict):
            for k in s.get('required', []):
                assert k in v, k
            for k, child in s.get('properties', {}).items():
                if k in v:
                    check(v[k], child)
        if isinstance(v, list) and 'items' in s:
            for x in v:
                check(x, s['items'])
    check(value, schema)

class StudioTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='rl-ui-test-')
        self.s = make_services('fixture', self.tmp.name)
        self.wid = 'ws-demo'
        self.task = self.s['catalog'].fixture[0]['task_id']

    def tearDown(self):
        self.tmp.cleanup()

    def draft(self, wid, value):
        cfg = self.s['catalog'].config(wid, self.task)
        return self.s['drafts'].save(wid, {'task_id': self.task, 'base_config_revision': cfg['config_revision'], 'overrides': {'agent.algorithm.entropy_coef': value, 'env.rewards.action_rate_l2.weight': -0.2}, 'notes': '观察主任务进展，再只调整平滑项。'})

    def test_contracts_match_live_data(self):
        check_schema(self.s['workspaces'].get(self.wid), 'workspace')
        cfg = self.s['catalog'].config(self.wid, self.task)
        check_schema(cfg, 'task')
        for f in cfg['fields']:
            check_schema(f, 'field')
        snap = self.s['events'].snapshot(self.wid, 'run-0-current')
        check_schema(snap, 'run')
        for metric in snap['metrics']:
            check_schema(metric, 'metric')

    def test_draft_persistence_and_revision(self):
        a = self.draft(self.wid, 0.02)
        check_schema(a, 'draft')
        self.assertEqual(make_services('fixture', self.tmp.name)['drafts'].list(self.wid)[0]['notes'], a['notes'])
        changed = dict(a, overrides={'agent.algorithm.entropy_coef': 0.03})
        b = self.s['drafts'].save(self.wid, changed)
        self.assertEqual(b['draft_revision'], 2)
        original = next((f for f in self.s['catalog'].config(self.wid, self.task)['fields'] if f['path'] == 'agent.algorithm.entropy_coef'))
        self.assertEqual(original['default_value'], 0.01)

    def test_workspaces_do_not_mix_drafts(self):
        repo = self.s['workspaces'].repository
        other = dict(self.s['workspaces'].get(self.wid), workspace_id='ws-second', name='另一个演示工作区')
        repo.write('workspaces', [other])
        first = self.draft(self.wid, 0.02)
        second = self.draft('ws-second', 0.03)
        self.assertEqual([x['draft_id'] for x in self.s['drafts'].list(self.wid)], [first['draft_id']])
        self.assertEqual([x['draft_id'] for x in self.s['drafts'].list('ws-second')], [second['draft_id']])

    def test_snapshot_subscription_handoff(self):
        before = self.s['events'].snapshot(self.wid, 'run-0-current')
        self.s['runs'].started -= 6
        events = self.s['events'].after(self.wid, 'run-0-current', before['cursor'])
        self.assertGreater(len(events), 0)
        check_schema(events[-1], 'event')
        self.assertGreater(events[-1]['data']['iteration']['raw_index'], before['iteration']['raw_index'])
        self.assertEqual(self.s['events'].after(self.wid, 'run-0-current', events[-1]['cursor']), [])

    def test_completed_baseline_has_stable_cursor(self):
        a = self.s['events'].snapshot(self.wid, 'run-0-baseline')
        b = self.s['events'].snapshot(self.wid, 'run-0-baseline')
        self.assertEqual(a['cursor'], b['cursor'])
        self.assertEqual(a['run_state'], 'completed')

    def test_register_only_reads_selected_source(self):
        base = Path(self.tmp.name) / 'personal-source'
        (base / 'src/mjlab_microduck').mkdir(parents=True)
        sentinel = base / 'src/mjlab_microduck/keep.py'
        sentinel.write_text('unchanged = True\n')
        logs = Path(self.tmp.name) / 'training-records'
        (logs / 'one-run/params').mkdir(parents=True)
        (logs / 'one-run/params/agent.yaml').write_text('run_name: a-run\n')
        w = self.s['workspaces'].add({'name': '我的工作区', 'repo_path': str(base), 'logs_roots': [str(logs)]})
        self.assertEqual(sentinel.read_text(), 'unchanged = True\n')
        runs = self.s['runs'].list(w['workspace_id'])
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]['task_id'], None)

    def test_http_and_static_resources(self):
        server = StudioServer(('127.0.0.1', 0), self.s, ROOT / 'web')
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f'http://127.0.0.1:{server.server_port}'
        try:
            with urllib.request.urlopen(url + '/api/v1/workspaces') as r:
                envelope = json.load(r)
            self.assertEqual(envelope['schema_version'], 1)
            self.assertTrue(envelope['request_id'])
            with urllib.request.urlopen(url + '/styles/foundation.css') as r:
                self.assertIn('--paper', r.read().decode())
            with urllib.request.urlopen(url + '/') as r:
                self.assertIn('训练总览', r.read().decode())
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
if __name__ == '__main__':
    unittest.main()
