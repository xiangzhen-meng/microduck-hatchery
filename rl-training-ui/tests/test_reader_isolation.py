"""Positive concurrency checks: slow metrics never block unrelated resources."""
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from server.app import make_services

class ReaderIsolationTests(unittest.TestCase):
    def test_slow_event_snapshot_does_not_block_other_run(self):
        with tempfile.TemporaryDirectory(prefix='rl-ui-isolation-') as directory:
            services = make_services('fixture', directory)
            runs, events = services['runs'], services['events']
            original = runs.snapshot
            entered, release = threading.Event(), threading.Event()
            def read(wid, rid):
                if rid == 'run-0-current':
                    entered.set()
                    release.wait(5)
                return original(wid, rid)
            with patch.object(runs, 'snapshot', read), ThreadPoolExecutor(max_workers=2) as pool:
                slow = pool.submit(events.snapshot, 'ws-demo', 'run-0-current')
                try:
                    self.assertTrue(entered.wait(2))
                    fast = pool.submit(events.snapshot, 'ws-demo', 'run-0-baseline')
                    self.assertEqual(fast.result(timeout=2)['run_state'], 'completed')
                    self.assertEqual(len(runs.list('ws-demo')), 6)
                finally:
                    release.set()
                self.assertEqual(slow.result(timeout=2)['task_id'], runs.catalog.fixture[0]['task_id'])

    def test_slow_log_reader_does_not_block_discovery(self):
        with tempfile.TemporaryDirectory(prefix='rl-ui-discovery-') as directory:
            base = Path(directory)
            (base / 'source/src/mjlab_microduck').mkdir(parents=True)
            run = base / 'source/logs/record/params'
            run.mkdir(parents=True)
            (run / 'agent.yaml').write_text('run_name: preserved\n')
            services = make_services('readonly', base / 'state')
            w = services['workspaces'].add({'repo_path': str(base / 'source'), 'name': '临时验证'})
            wid = w['workspace_id']
            runs = services['runs']
            rid = runs.list(wid)[0]['run_id']
            entered, release = threading.Event(), threading.Event()
            def read(*args):
                entered.set()
                release.wait(5)
                return {'effective_config': {}, 'metrics': [], 'history': [], 'warnings': [],
                        'task_id': None, 'policy_name': 'preserved', 'run_state': 'unknown',
                        'last_metric_at': None, 'iteration': {}}
            with patch('server.services.runs.probe', read), ThreadPoolExecutor(max_workers=2) as pool:
                slow = pool.submit(runs.snapshot, wid, rid)
                try:
                    self.assertTrue(entered.wait(2))
                    fast = pool.submit(runs.list, wid, refresh=True)
                    self.assertEqual(fast.result(timeout=2)[0]['run_id'], rid)
                finally:
                    release.set()
                self.assertEqual(slow.result(timeout=2)['metrics'], [])
                self.assertEqual((run / 'agent.yaml').read_text(), 'run_name: preserved\n')

    def test_catalog_cache_restores_and_invalidates_with_source(self):
        with tempfile.TemporaryDirectory(prefix='rl-ui-catalog-cache-') as directory:
            base = Path(directory)
            source = base / 'source'
            module = source / 'src/mjlab_microduck/config.py'
            module.parent.mkdir(parents=True)
            module.write_text('VALUE = 1\n')
            services = make_services('readonly', base / 'state')
            wid = services['workspaces'].add({'repo_path': str(source), 'name': '临时缓存验证'})['workspace_id']
            def read(workspace, script, arguments=()):
                return {'task_id': 'Task', 'value': module.read_text()} if arguments else {'tasks': [{'task_id': 'Task', 'title': 'Task'}]}
            with patch('server.services.catalog.probe', side_effect=read) as reader:
                first = services['catalog'].config(wid, 'Task')
                self.assertEqual(reader.call_count, 2)
                restarted = make_services('readonly', base / 'state')
                self.assertEqual(restarted['catalog'].config(wid, 'Task'), first)
                self.assertEqual(reader.call_count, 2)
                module.write_text('VALUE = 200\n')
                updated = restarted['catalog'].config(wid, 'Task')
                self.assertEqual(updated['value'], 'VALUE = 200\n')
                self.assertEqual(reader.call_count, 4)
