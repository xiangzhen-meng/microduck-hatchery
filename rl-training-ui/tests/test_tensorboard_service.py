"""CPU integration: real TensorBoard, HTTP proxy and exact-process lifecycle in /tmp."""
import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from integration.run_manifest import begin_run
from integration.tensorboard_service import identity, start_tensorboard, stop_tensorboard
from server.app import make_services, ROOT
from server.routing import StudioServer


class TensorboardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='rl-ui-tensorboard-')
        self.repo = Path(self.tmp.name) / 'repo'
        (self.repo / 'src/mjlab_microduck').mkdir(parents=True)
        self.run = self.repo / 'logs/rsl_rl/test/run'
        self.run.mkdir(parents=True)
        self.manifest = begin_run(self.run, task_id='CPU-Only', policy_name='cpu-only',
                                  experiment_name='test', algorithm='PPO', effective_config={},
                                  planned_iterations=1)
        self.training = subprocess.Popen([sys.executable, '-B', '-c', 'import time; time.sleep(120)'],
                                         cwd=self.repo, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
        self.server = None
        self.manager = None

    def tearDown(self):
        if self.manager:
            stop_tensorboard(self.run)
            self.wait(lambda: json.loads((self.run/'tensorboard.json').read_text())['state'] in ('stopped','failed'))
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        if self.training.poll() is None:
            self.training.terminate()
        self.training.wait(timeout=5)
        self.tmp.cleanup()

    def wait(self, predicate, timeout=25):
        end = time.monotonic()+timeout
        while time.monotonic()<end:
            value = predicate()
            if value:
                return value
            time.sleep(.1)
        self.fail('CPU TensorBoard check timed out')

    def launch(self):
        first = start_tensorboard(self.repo,self.run,self.manifest['run_id'],self.training.pid)
        self.manager = first['manager']
        self.wait(lambda: json.loads((self.run/'tensorboard.json').read_text())['state']=='running')
        return json.loads((self.run/'tensorboard.json').read_text())

    def test_real_proxy_idempotent_attachment_and_training_exit_cleanup(self):
        record=self.launch()
        again=start_tensorboard(self.repo,self.run,self.manifest['run_id'],self.training.pid)
        self.assertEqual(record['manager']['pid'],again['manager']['pid'])
        services=make_services('readonly',Path(self.tmp.name)/'state')
        workspace=services['workspaces'].add({'repo_path':str(self.repo)})
        self.server=StudioServer(('127.0.0.1',0),services,ROOT/'web')
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        client=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=5)
        client.request('GET',record['proxy_url'].removesuffix('/view/'))
        response=client.getresponse();binding=json.loads(response.read())['data']
        self.assertEqual(response.status,200)
        self.assertTrue(binding['mapping_verified'])
        self.assertEqual(binding['tensorboard_pid'],record['tensorboard']['pid'])
        client.request('GET',binding['url'])
        response=client.getresponse();html=response.read()
        self.assertEqual(response.status,200)
        self.assertIn(b'tensorboard',html.lower())
        client.request('GET',binding['url']+'data/plugins_listing')
        response=client.getresponse();plugins=json.loads(response.read())
        self.assertEqual(response.status,200)
        self.assertIn('scalars',plugins)
        client.request('HEAD',binding['url'])
        response=client.getresponse();self.assertEqual(response.status,200);response.read()
        client.request('POST',binding['url']+'data/plugin/scalars/scalars_multirun',
                       body='tag=CPU-test&runs=.',headers={'Content-Type':'application/x-www-form-urlencoded'})
        response=client.getresponse();self.assertEqual(response.status,200);json.loads(response.read())
        client.close()
        self.training.terminate();self.training.wait(timeout=5)
        self.wait(lambda: json.loads((self.run/'tensorboard.json').read_text())['state']=='stopped')
        self.assertIsNone(identity(record['tensorboard']['pid']))

    def test_stop_tensorboard_preserves_training(self):
        record=self.launch()
        stop_tensorboard(self.run)
        self.wait(lambda: json.loads((self.run/'tensorboard.json').read_text())['state']=='stopped')
        self.assertIsNone(identity(record['tensorboard']['pid']))
        self.assertIsNone(self.training.poll())


if __name__=='__main__':
    unittest.main()
