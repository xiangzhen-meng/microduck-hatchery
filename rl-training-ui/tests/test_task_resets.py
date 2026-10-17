"""Positive task-start contract checks; no environment, physics or rendering runs."""
from copy import deepcopy
from types import SimpleNamespace
import unittest

from contracts.task_resets import validate_task_reset
from server.services.visualizations import VisualizationService
from workers.evaluation.task_resets import TaskResetController

try:
    import torch
except ImportError:
    torch = None


def reset_fixture(kind, params, task='Mjlab-StandUp-Flat-Test'):
    calls = []
    def native(env, ids, **values):
        calls.append(('pose', deepcopy(values)))
    native.__module__ = 'mjlab_microduck.tasks.mdp'
    native.__name__ = kind
    cfg = SimpleNamespace(func=native, params=deepcopy(params))
    manager = SimpleNamespace(active_terms={'reset': ['pose_event']}, get_term_cfg=lambda _: cfg)
    env = SimpleNamespace(event_manager=manager, calls=calls)
    def reset(seed):
        calls.append(('before', seed))
        cfg.func(env, [0], **cfg.params)
        calls.append(('after', seed))
    env.reset = reset
    return env, cfg, TaskResetController(env, task)


class TaskResetTests(unittest.TestCase):
    def test_pose_is_applied_in_native_order_and_repeated_reset_keeps_selection(self):
        params = {'face_down_prob': .2, 'face_up_prob': .2, 'sitting_prob': .3,
                  'standing_prob': .3, 'prone_z_min': .05, 'prone_z_max': .09,
                  'sitting_joint_overrides': {2: .8}}
        env, cfg, controller = reset_fixture('set_random_ground_state', params)
        original = deepcopy(cfg.params)
        controller.reset(42, 'back', 'cpu-back')
        self.assertEqual([row[0] for row in env.calls], ['before', 'pose', 'after'])
        actual = env.calls[1][1]
        self.assertEqual([actual[k] for k in ('face_down_prob', 'face_up_prob', 'sitting_prob', 'standing_prob')], [0., 1., 0., 0.])
        self.assertEqual(actual['sitting_joint_overrides'], original['sitting_joint_overrides'])
        self.assertEqual(actual['prone_z_min'], original['prone_z_min'])
        self.assertEqual(cfg.params, original)
        self.assertEqual(controller.state()['applied_command_id'], 'cpu-back')
        controller.reset(42, command_id='cpu-repeat')
        self.assertEqual(env.calls[4][1], actual)
        controller.reset(42, 'task-default', 'cpu-default')
        self.assertEqual(env.calls[7][1], original)

    def test_recovery_teacher_keeps_catalog_and_angle_pools(self):
        params = {'catalog_path': '/native/catalog.json', 'play': True,
                  'stages': [{'probabilities': [.5, .5, 0, 0, 0, 0], 'back_min_deg': 60},
                             {'probabilities': [.2, .2, .2, .1, .1, .2], 'back_min_deg': 15}]}
        env, cfg, controller = reset_fixture('recovery_teacher_reset', params)
        self.assertEqual(len(controller.descriptor['poses']), 7)
        for index, pose in enumerate(('standing', 'sitting', 'front', 'back_left', 'back_right', 'back_flat')):
            controller.reset(42, pose, 'cpu-' + pose)
            actual = env.calls[-2][1]
            self.assertEqual(actual['catalog_path'], params['catalog_path'])
            self.assertTrue(actual['play'])
            self.assertEqual([s['back_min_deg'] for s in actual['stages']], [60, 15])
            for stage in actual['stages']:
                self.assertEqual(stage['probabilities'], [float(i == index) for i in range(6)])
        self.assertEqual(cfg.params, params)

    def test_velstand_only_exposes_supported_native_pose_variants(self):
        params = {'prone_z_min': .10, 'prone_z_max': .12, 'side_prob': .5, 'z_stand': .139439}
        env, cfg, controller = reset_fixture('xgoduck_mixed_reset', params, 'Mjlab-VelStand-Flat-XgoDuck')
        for pose, probs in [('front', (1, 1, 0, 0)), ('back', (1, 0, 0, 0)),
                            ('side', (1, 1, 0, 1)), ('crouch', (0, 1, 1, 0)), ('standing', (0, 1, 0, 0))]:
            controller.reset(42, pose)
            actual = env.calls[-2][1]
            self.assertEqual(tuple(actual[k] for k in ('prone_prob', 'face_down_prob', 'crouch_prob', 'side_prob')), probs)
            self.assertEqual(actual['prone_z_max'], .12)
        _, _, legacy = reset_fixture('maybe_set_random_prone_orientation', {}, 'Mjlab-VelStand-Flat-MicroDuck')
        self.assertNotIn('side', [p['id'] for p in legacy.descriptor['poses']])
        self.assertEqual(cfg.params, params)

    def test_ground_reset_does_not_add_recovery_actions_to_unrelated_tasks(self):
        for task in ('Mjlab-SitStand-Flat-MicroDuck', 'Mjlab-BallKick-Flat-MicroDuck', 'Mjlab-Velocity-Flat-XgoDuck'):
            env, cfg, controller = reset_fixture('set_random_ground_state', {}, task)
            self.assertIsNone(controller.descriptor)
            self.assertIsNone(controller.state())
            self.assertEqual(cfg.func.__name__, 'set_random_ground_state')
            controller.reset(42)
            self.assertEqual([r[0] for r in env.calls], ['before', 'pose', 'after'])

    def test_http_accepts_worker_pose_descriptor_without_simulation_imports(self):
        _, _, controller = reset_fixture('set_random_ground_state', {})
        body = {'action': 'task_reset', 'pose_id': 'front', 'command_id': 'cpu-pose', 'generation': 1}
        self.assertEqual(validate_task_reset(body, controller.descriptor)['label'], '趴姿')
        manager = SimpleNamespace(get=lambda *_: {'kind': 'policy', 'protocol': {'task_resets': controller.descriptor}}, command=lambda _w, _s, b: b)
        service = VisualizationService(None, None, None, None, manager, None)
        self.assertEqual(service.control('cpu', 'cpu-session', body), body)
        from tests.test_studio import check_schema
        check_schema(body, 'visualization-control')
        check_schema({'kind': 'policy', 'workspace_id': 'cpu', 'session_id': 'cpu-session',
                      'status': 'paused', 'generation': 1, 'frame_seq': 0, 'message': '',
                      'created_at': 0., 'device': 'cpu', 'model': {}, 'profile': {},
                      'protocol': {'task_resets': controller.descriptor}}, 'visualization-session')
        check_schema({'session_id': 'cpu-session', 'generation': 2, 'frame_seq': 1,
                      'episode': 2, 'control_step': 0, 'sim_time': 0.,
                      'diagnostics': {'source': 'CPU task-start fixture',
                                      'initial_pose': controller.state()}}, 'visualization-frame')


@unittest.skipIf(torch is None, 'Native tensor checks require the shared runtime, CUDA hidden')
class NativeRecoveryStartTests(unittest.TestCase):
    def teacher(self):
        import json
        from mjlab.tasks.registry import load_env_cfg
        import mjlab_microduck.tasks
        cfg = load_env_cfg('Mjlab-StandUp-Flat-XgoDuck-Teacher', play=True)
        event = cfg.events['set_ground_state']
        from pathlib import Path
        catalog = json.loads(Path(event.params['catalog_path']).read_text())
        sample = catalog['groups']['standing'][0]
        class Scene(dict):
            pass
        scene = Scene(robot=SimpleNamespace(joint_names=catalog['joint_names']))
        scene.terrain = SimpleNamespace(env_origins=torch.zeros((1, 3)))
        env = SimpleNamespace(num_envs=1, device='cpu', scene=scene,
                              sim=SimpleNamespace(data=SimpleNamespace(qpos=torch.zeros((1, len(sample))), qvel=torch.zeros((1, len(sample)-1)))))
        env.event_manager = SimpleNamespace(active_terms={'reset': ['set_ground_state']}, get_term_cfg=lambda _: event)
        def reset(seed):
            torch.manual_seed(seed)
            env.sim.data.qpos.zero_(); env.sim.data.qvel.fill_(1.)
            event.func(env, torch.tensor([0]), **event.params)
        env.reset = reset
        controller = TaskResetController(env, 'Mjlab-StandUp-Flat-XgoDuck-Teacher')
        return env, controller

    def test_actual_native_catalog_selects_each_class_and_clears_velocity(self):
        env, controller = self.teacher()
        for label, pose in enumerate(('standing', 'sitting', 'front', 'back_left', 'back_right', 'back_flat')):
            controller.reset(42, pose, 'cpu-' + pose)
            self.assertEqual(env._recovery_teacher_state['labels'].item(), label)
            self.assertEqual(env._recovery_teacher_state['episode_stage'].item(), 4)
            self.assertTrue(torch.isfinite(env.sim.data.qpos).all())
            self.assertTrue(torch.all(env.sim.data.qvel == 0))
            self.assertAlmostEqual(float(torch.linalg.vector_norm(env.sim.data.qpos[0, 3:7])), 1., places=5)
            first = env.sim.data.qpos.clone()
            controller.reset(42)
            self.assertTrue(torch.equal(env.sim.data.qpos, first))

    def test_registered_task_capabilities_are_separate(self):
        from mjlab.tasks.registry import load_env_cfg
        import mjlab_microduck.tasks
        expected = {'Mjlab-Velocity-Flat-XgoDuck': None,
                    'Mjlab-VelStand-Flat-XgoDuck': 'xgoduck_mixed_reset',
                    'Mjlab-StandUp-Flat-XgoDuck-Teacher': 'recovery_teacher_reset'}
        for task, function in expected.items():
            cfg = load_env_cfg(task, play=True)
            manager = SimpleNamespace(active_terms={'reset': [name for name, event in cfg.events.items() if event.mode == 'reset']}, get_term_cfg=lambda name: cfg.events[name])
            controller = TaskResetController(SimpleNamespace(event_manager=manager), task)
            if function:
                self.assertTrue(controller.descriptor['source'].endswith('.' + function))
            else:
                self.assertIsNone(controller.descriptor)
