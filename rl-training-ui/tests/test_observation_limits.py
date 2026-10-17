"""CPU checks for continuous policy observation; never create a simulator."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from server.processes.evaluation_manager import EvaluationManager
from server.services.evaluation_profiles import PROFILE
from server.services.visualizations import VisualizationService
from tests.test_studio import check_schema
from workers.evaluation.run_limits import ignore_episode_timeouts, stop_reason


class ObservationLimitTests(unittest.TestCase):
    def test_episode_clock_is_removed_without_changing_physics_or_failures(self):
        def time_out(): pass
        time_out.__module__ = 'mjlab.envs.mdp.terminations'
        def out_of_bounds(): pass
        def fell_over(): pass
        terrain = SimpleNamespace(func=out_of_bounds, time_out=True)
        fall = SimpleNamespace(func=fell_over, time_out=False)
        physics = SimpleNamespace(timestep=.005, decimation=4)
        actuators = object()
        cfg = SimpleNamespace(episode_length_s=6, physics=physics, actuators=actuators,
            terminations={'episode_clock': SimpleNamespace(func=time_out, time_out=True),
                          'out_of_bounds': terrain, 'fell_over': fall})
        self.assertEqual(ignore_episode_timeouts(cfg), ['episode_clock'])
        self.assertEqual(cfg.terminations, {'out_of_bounds': terrain, 'fell_over': fall})
        self.assertEqual(cfg.episode_length_s, 6)
        self.assertIs(cfg.physics, physics)
        self.assertIs(cfg.actuators, actuators)

    def test_continuous_observation_passes_six_seconds_and_only_stops_on_failure(self):
        for step in (299, 300, 301, 6000, 300000):
            self.assertIsNone(stop_reason(False, step, .02, None))
        self.assertEqual(stop_reason(True, 301, .02, None), 'environment')
        self.assertIsNone(stop_reason(False, 349, .02, 7))
        self.assertEqual(stop_reason(False, 350, .02, 7), 'duration')

    def test_selection_defaults_to_continuous_and_accepts_user_duration(self):
        with tempfile.TemporaryDirectory(prefix='rl-ui-observation-') as tmp:
            repo = Path(tmp)
            (repo / 'src/mjlab_microduck').mkdir(parents=True)
            service = VisualizationService(
                SimpleNamespace(get=lambda wid: {'source': 'filesystem', 'repo_path': str(repo)}),
                SimpleNamespace(get=lambda wid, rid: {'task_id': 'test-task', 'run_path': str(repo / 'logs')}),
                SimpleNamespace(resolve=lambda wid, rid, cid: (repo / 'model.pt', {'filename': 'model.pt'})),
                SimpleNamespace(get=lambda wid, tid, pid: dict(PROFILE, task_id=tid)),
                SimpleNamespace(device='cpu-contract-only'),
                SimpleNamespace(selection=lambda wid, mid, tid: {'model_id': mid, 'task_id': tid}))
            body = {'run_id': 'run', 'checkpoint_id': 'checkpoint', 'task_id': 'test-task', 'model_id': 'model'}
            for requested in ({}, {'sim_seconds': None}, {'sim_seconds': 7}, {'sim_seconds': 1200}):
                request = {**body, **requested}
                check_schema(request, 'visualization-request')
                spec = service.preflight('workspace', request)
                self.assertEqual(spec['sim_seconds'], requested.get('sim_seconds'))
                self.assertIsNone(spec['profile']['max_wall_seconds'])
                self.assertTrue(spec['profile']['ignore_episode_timeouts'])
                check_schema(spec['profile'], 'evaluation-profile')

    def test_connected_session_has_no_wall_clock_cutoff(self):
        manager = object.__new__(EvaluationManager)
        manager.stop = Mock()
        session = {'workspace_id': 'workspace', 'session_id': 'session', 'status': 'paused',
                   'profile': {'max_wall_seconds': None}, '_created': 0,
                   '_last_seen': 100000, '_stop': Mock()}
        session['_stop'].wait.side_effect = [False, True]
        with patch('server.processes.evaluation_manager.time.monotonic', return_value=100000):
            manager._watch(session)
        manager.stop.assert_not_called()
        session['_last_seen'] = 99969
        session['_stop'].wait.side_effect = [False]
        with patch('server.processes.evaluation_manager.time.monotonic', return_value=100000):
            manager._watch(session)
        manager.stop.assert_called_once_with('workspace', 'session', '页面连接已离开')
