import ast
import hashlib
import json
import tempfile
import shutil
import unittest
from pathlib import Path
from server.app import make_services, ROOT
from adapters.log_discovery import discover
from integration.run_manifest import begin_run, mark_state
from test_studio import check_schema


class ManagementTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='rl-ui-management-')
        self.base = Path(self.tmp.name)
        self.source = self.base / 'personal'
        (self.source / 'src/mjlab_microduck').mkdir(parents=True)
        self.s = make_services('fixture', self.base / 'ui-state')
        self.w = self.s['workspaces'].add({'name': '个人实验', 'repo_path': str(self.source)})
        self.wid = self.w['workspace_id']

    def tearDown(self):
        self.tmp.cleanup()

    def run_folder(self, name, task=None):
        directory = self.source / 'logs/rsl_rl/velocity' / name
        (directory / 'params').mkdir(parents=True)
        (directory / 'params/agent.yaml').write_text('run_name: gait_v2\nexperiment_name: velocity\n')
        if task:
            (directory / 'manifest.json').write_text(json.dumps({'task_id': task, 'policy_name': name}))
        return directory

    def test_auto_discovery_metadata_and_deduplication(self):
        run = self.run_folder('one', 'Mjlab-Velocity-Flat-MicroDuck')
        (run / 'events.out.tfevents.one').write_bytes(b'')
        (run / 'events.out.tfevents.two').write_bytes(b'')
        (run / 'model_250.pt').write_bytes(b'fixture')
        (run / 'model_500.pt').write_bytes(b'fixture')
        self.run_folder('old-unclassified')
        roots = self.s['workspaces'].get(self.wid)['discovered_logs_roots']
        self.assertEqual(roots, [str(self.source / 'logs')])
        records = self.s['runs'].list(self.wid)
        self.assertEqual(len(records), 2)
        identified = next(x for x in records if x['task_id'])
        self.assertEqual(identified['task_id_source'], 'manifest')
        self.assertEqual(identified['checkpoint_count'], 2)
        self.assertTrue(identified['has_metrics'])
        self.assertEqual(sum(x['task_id'] == 'Mjlab-Velocity-Flat-MicroDuck' for x in records), 1)
        self.assertEqual(len(discover([str(self.source / 'logs'), str(run)])['runs']), 2)
        for record in records:
            check_schema(record, 'run-record')

    def test_remove_restore_keeps_files_and_does_not_reappear(self):
        directory = self.run_folder('keep-record', 'Mjlab-Velocity-Flat-MicroDuck')
        before = {str(x.relative_to(directory)): x.read_bytes() for x in directory.rglob('*') if x.is_file()}
        run = self.s['runs'].list(self.wid)[0]
        self.s['runs'].set_removed(self.wid, run['run_id'], True)
        self.assertEqual(self.s['runs'].list(self.wid, refresh=True), [])
        self.assertTrue(self.s['runs'].list(self.wid, True)[0]['removed'])
        restarted = make_services('readonly', self.base / 'ui-state')
        self.assertEqual(restarted['runs'].list(self.wid), [])
        self.s['runs'].set_removed(self.wid, run['run_id'], False)
        self.assertEqual(len(self.s['runs'].list(self.wid)), 1)
        after = {str(x.relative_to(directory)): x.read_bytes() for x in directory.rglob('*') if x.is_file()}
        self.assertEqual(before, after)

    def test_manual_import_and_old_task_mapping_only_write_ui(self):
        external = self.base / 'external-record'
        (external / 'params').mkdir(parents=True)
        (external / 'params/agent.yaml').write_text('run_name: old_gait\n')
        self.s['catalog'].list = lambda wid: {'tasks': [{'task_id': 'Registered-Task'}]}
        record = self.s['runs'].register(self.wid, {'run_path': str(external), 'task_id': 'Registered-Task', 'title': '人工核对的旧记录'})
        self.assertEqual(record['task_id_source'], 'ui_mapping')
        self.assertEqual(record['task_id'], 'Registered-Task')
        self.assertEqual(record['title'], '人工核对的旧记录')
        self.assertFalse((external / 'manifest.json').exists())
        self.assertEqual((external / 'params/agent.yaml').read_text(), 'run_name: old_gait\n')
        self.assertEqual(len(self.s['runs'].list(self.wid)), 1)

    def test_workspace_edit_remove_and_reregister(self):
        self.run_folder('a')
        updated = self.s['workspaces'].update(self.wid, {'name': '已改名', 'auto_logs': False, 'logs_roots': [str(self.source / 'logs')]})
        self.assertEqual(updated['name'], '已改名')
        self.assertEqual(updated['discovered_logs_roots'], [])
        self.s['workspaces'].remove(self.wid)
        self.assertNotIn(self.wid, [x['workspace_id'] for x in self.s['workspaces'].list()])
        self.assertTrue((self.source / 'logs/rsl_rl/velocity/a/params/agent.yaml').exists())
        restored = self.s['workspaces'].add({'repo_path': str(self.source)})
        self.assertEqual(restored['workspace_id'], self.wid)

    def test_draft_delete_is_scoped_to_workspace(self):
        demo = self.s['workspaces'].get('ws-demo')
        task = self.s['catalog'].fixture[0]['task_id']
        cfg = self.s['catalog'].config(demo['workspace_id'], task)
        draft = self.s['drafts'].save('ws-demo', {'task_id': task, 'base_config_revision': cfg['config_revision'], 'overrides': {}, 'notes': '保留模型'})
        self.s['drafts'].remove('ws-demo', draft['draft_id'])
        self.assertEqual(self.s['drafts'].list('ws-demo'), [])
        self.assertTrue(self.source.is_dir())

    def test_manifest_hook_freezes_config_and_reads_as_one_run(self):
        directory = self.base / 'fresh-run'
        directory.mkdir()
        record = begin_run(directory, task_id='Registered-Task', policy_name='gait_v3',
                           experiment_name='velocity', algorithm='PPO', effective_config={'agent': {'entropy_coef': 0.01}},
                           start_index=2000, planned_iterations=500)
        check_schema(record, 'run-manifest')
        frozen = (directory / 'params/effective_config.json').read_bytes()
        self.assertEqual(hashlib.sha256(frozen).hexdigest(), record['config']['effective_sha256'])
        updated = mark_state(directory, record['run_id'], 'completed')
        self.assertEqual(updated['task_id'], 'Registered-Task')
        self.assertTrue(updated['ended_at'])
        self.assertEqual((directory / 'params/effective_config.json').read_bytes(), frozen)
        found = discover([str(directory)])['runs']
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]['manifest_run_id'], record['run_id'])
        self.assertEqual(found[0]['run_state'], 'completed')

    def test_backend_dependency_boundaries(self):
        forbidden = {'torch', 'mujoco', 'warp', 'mjlab', 'mjlab_microduck', 'integration'}
        for path in (ROOT / 'server').rglob('*.py'):
            imports = []
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.Import): imports.extend(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module: imports.append(node.module)
            self.assertTrue(all(module.split('.')[0] not in forbidden for module in imports), str(path))
            if path.name == 'routing.py':
                self.assertTrue(all(not module.startswith(('adapters', 'server.services', 'server.repositories')) for module in imports))
            if path.parent.name == 'repositories':
                self.assertTrue(all(not module.startswith(('adapters', 'server.services')) for module in imports))

    def test_standard_identity_survives_move_and_duplicate_copy(self):
        original = self.base / 'standard-original'
        original.mkdir()
        record = begin_run(original, task_id='Registered-Task', policy_name='gait', experiment_name='velocity',
                           algorithm='PPO', effective_config={}, planned_iterations=5)
        duplicate = self.base / 'standard-copy'
        shutil.copytree(original, duplicate)
        found = discover([str(original), str(duplicate)])
        self.assertEqual(len(found['runs']), 1)
        self.assertEqual(found['runs'][0]['run_id'], record['run_id'])
        self.assertTrue(found['warnings'])
        moved = self.base / 'standard-moved'
        original.rename(moved)
        self.assertEqual(discover([str(moved)])['runs'][0]['run_id'], record['run_id'])
