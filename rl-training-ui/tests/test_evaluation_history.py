"""CPU-only history reads: source identity, complete reports, ordering and HTTP transport."""
import hashlib
import json
import os
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from server.app import make_services, ROOT
from server.routing import StudioServer


class EvaluationHistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='rl-ui-evaluation-history-', dir='/tmp')
        self.repo = Path(self.tmp.name) / 'repo'
        (self.repo / 'src/mjlab_microduck').mkdir(parents=True)
        self.services = make_services('readonly', Path(self.tmp.name) / 'state')
        self.wid = self.services['workspaces'].add({'repo_path': str(self.repo)})['workspace_id']

    def tearDown(self):
        self.tmp.cleanup()

    def run_directory(self, name):
        run = self.repo / 'logs' / name
        (run / 'params').mkdir(parents=True)
        (run / 'params/agent.yaml').write_text('run_name: ' + name + '\n')
        (run / 'evaluations').mkdir()
        return run

    def save(self, run, step, successes, at):
        data = {'iteration': step, 'checkpoint': str(run / f'model_{step}.pt'),
                'overall': {'attempts': 100, 'successes': successes, 'success_rate': successes / 100},
                'classes': {'standing': {'episodes': 20, 'no_fall_rate': 1.0},
                            'front': {'mean_recovery_s': None}},
                'settings': {'num_envs': 64, 'seeds': [1042], 'timeout_s': 8},
                'criteria': {'hold_s': .5}, 'records': [{'private_episode': True}]}
        path = run / 'evaluations' / f'model_{step}.json'
        path.write_text(json.dumps(data))
        os.utime(path, (at, at))
        return path

    def rid(self, run):
        return next(r['run_id'] for r in self.services['runs'].list(self.wid, refresh=True)
                    if r['run_path'] == str(run))

    def test_reports_preserve_sources_and_sort_by_completion_time(self):
        run = self.run_directory('one')
        first = self.save(run, 500, 70, 2000)
        second = self.save(run, 1000, 90, 1000)
        original = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in (first, second)}
        (run / 'evaluations/model_1500.status.json').write_text('{"state":"running"}')
        data = self.services['evaluation_history'].list(self.wid, self.rid(run))
        self.assertEqual([r['iteration'] for r in data['evaluations']], [500, 1000])
        self.assertEqual(data['evaluations'][0]['overall']['success_rate'], .7)
        self.assertIsNone(data['evaluations'][0]['classes']['front']['mean_recovery_s'])
        self.assertEqual(data['evaluations'][0]['settings']['seeds'], [1042])
        self.assertNotIn('records', data['evaluations'][0])
        self.assertEqual(data['warnings'], [])
        self.assertEqual(original, {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in original})

    def test_cache_refresh_and_record_isolation(self):
        one, two = (self.run_directory(name) for name in ('one', 'two'))
        self.save(one, 500, 70, 1000)
        self.save(two, 500, 90, 1001)
        history = self.services['evaluation_history']
        rid_one, rid_two = self.rid(one), self.rid(two)
        self.assertEqual(history.list(self.wid, rid_one)['evaluations'][0]['overall']['success_rate'], .7)
        self.assertEqual(history.list(self.wid, rid_two)['evaluations'][0]['overall']['success_rate'], .9)
        self.save(one, 500, 80, 1002)
        refreshed = history.list(self.wid, rid_one)
        self.assertEqual(refreshed['evaluations'][0]['overall']['success_rate'], .8)
        refreshed['evaluations'][0]['settings']['num_envs'] = 9999
        self.assertEqual(history.list(self.wid, rid_one)['evaluations'][0]['settings']['num_envs'], 64)

    def test_history_http_and_record_without_assessments(self):
        run, empty = (self.run_directory(name) for name in ('one', 'empty'))
        self.save(run, 500, 70, 1000)
        rid = self.rid(run)
        self.assertEqual(self.services['evaluation_history'].list(self.wid, self.rid(empty))['evaluations'], [])
        server = StudioServer(('127.0.0.1', 0), self.services, ROOT / 'web')
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(f'http://127.0.0.1:{server.server_port}/api/v1/workspaces/{self.wid}/runs/{rid}/evaluations') as response:
                data = json.load(response)['data']
            self.assertEqual(data['run_id'], rid)
            self.assertEqual(data['workspace_id'], self.wid)
            self.assertEqual(data['evaluations'][0]['checkpoint'], 'model_500.pt')
        finally:
            server.shutdown()
            server.server_close()

    def test_walking_report_retains_its_kind_and_statistics(self):
        run = self.run_directory('walking')
        path = self.save(run, 9999, 80, 1000)
        report = json.loads(path.read_text())
        report.update(kind='walking', classes={'forward': {'steady_mae_xy': .123, 'steady_mape_xy': .45}})
        path.write_text(json.dumps(report))
        saved = self.services['evaluation_history'].list(self.wid, self.rid(run))['evaluations'][0]
        self.assertEqual(saved['kind'], 'walking')
        self.assertEqual(saved['classes']['forward']['steady_mape_xy'], .45)
