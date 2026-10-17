"""CPU checks: real native velocity-kick function, synthetic tensors, no physics."""
import unittest
from types import SimpleNamespace
from copy import deepcopy
from contracts.disturbance_controls import validate_disturbance
from workers.evaluation.disturbances import DisturbanceController, freeze_pose_targets
from server.services.visualizations import VisualizationService

try:
    import torch
except ImportError:
    torch = None


def push_by_setting_velocity(env, ids, velocity_range):
    env.calls.append(velocity_range)


push_by_setting_velocity.__module__ = 'mjlab.envs.mdp.events'


def environment(function=push_by_setting_velocity):
    cfg = SimpleNamespace(func=function, interval_range_s=(.5, 1.), params={'velocity_range': {'x': (-.2, .2), 'y': (-.2, .2)}})
    manager = SimpleNamespace(active_terms={'interval': ['push_robot'], 'reset': ['reset_base']},
                              get_term_cfg=lambda name: cfg if name == 'push_robot' else SimpleNamespace(func=lambda *_: None))
    delegated = []
    manager.apply = lambda *args, **kwargs: delegated.append((args, kwargs))
    env = SimpleNamespace(event_manager=manager, calls=[], num_envs=1, device='cpu', common_step_counter=0, step_dt=.02, delegated=delegated)
    return env


class DisturbanceControlTests(unittest.TestCase):
    def test_default_blocks_periodic_events_and_keeps_reset_native(self):
        env = environment()
        controller = DisturbanceController(env, 42)
        for _ in range(500):
            env.event_manager.apply('interval', dt=.02)
        self.assertEqual(env.calls, [])
        self.assertFalse(controller.state()[0]['enabled'])
        self.assertEqual(controller.state()[0]['count'], 0)
        self.assertIsNone(controller.state()[0]['next_in_s'])
        env.event_manager.apply('reset', env_ids=None, global_env_step_count=0)
        self.assertEqual(len(env.delegated), 1)
        self.assertEqual(controller.other_events[0]['mode'], 'reset')

    def test_freeze_only_removed_pose_targets_and_keep_dimensions(self):
        cls = type('UniformPoseCommand', (), {'__module__': 'mjlab_microduck.tasks.mdp'})
        head = SimpleNamespace(class_type=cls, ranges=((-1., 1.),) * 4, zero_command_prob=0.)
        body = SimpleNamespace(class_type=cls, ranges=((-1., 1.),) * 6, zero_command_prob=0.)
        twist = SimpleNamespace(ranges={'x': [-1, 1]})
        cfg = SimpleNamespace(commands={'head_pose': head, 'body_pose': body, 'twist': twist})
        original = deepcopy(cfg)
        fixed = freeze_pose_targets(cfg)
        self.assertEqual([len(r['values']) for r in fixed], [4, 6])
        self.assertEqual(head.ranges, ((0., 0.),) * 4)
        self.assertEqual(body.ranges, ((0., 0.),) * 6)
        self.assertEqual(head.zero_command_prob, 1.)
        self.assertEqual(twist.ranges, original.commands['twist'].ranges)

    def test_http_contract_accepts_current_worker_descriptor_and_preserves_request(self):
        env = environment()
        controller = DisturbanceController(env, 42)
        entries = controller.descriptors()
        body = {'action': 'disturbance', 'name': 'push_robot', 'mode': 'configure', 'enabled': True,
                'strength': [.4, .2, 0, 0, 0, .5], 'interval_s': [2., 3.], 'generation': 1, 'command_id': 'cpu-config'}
        before = deepcopy(body)
        self.assertEqual(validate_disturbance(body, entries), entries[0])
        manager = SimpleNamespace(get=lambda *_: {'kind': 'policy', 'protocol': {'disturbances': entries}}, command=lambda _wid, _sid, b: b)
        service = VisualizationService(None, None, None, None, manager, None)
        self.assertEqual(service.control('cpu', 'cpu-session', body), before)
        controller.set(body)
        self.assertEqual(controller.state()[0]['strength'], [.4, .2, 0, 0, 0, .5])
        self.assertEqual(controller.state()[0]['interval_s'], [2., 3.])
        self.assertEqual(controller.state()[0]['applied_command_id'], 'cpu-config')
        self.assertEqual(body, before)
        self.assertEqual(env.event_manager.get_term_cfg('push_robot').params['velocity_range']['x'], (-.2, .2))
        from tests.test_studio import check_schema
        check_schema(body, 'visualization-control')


@unittest.skipIf(torch is None, 'Run native tensor checks with the shared runtime, CUDA hidden')
class NativeDisturbanceTests(unittest.TestCase):
    def test_current_registered_pose_configs_are_frozen_without_class_type(self):
        from mjlab.tasks.registry import load_env_cfg
        import mjlab_microduck.tasks
        cfg = load_env_cfg('Mjlab-VelStand-Flat-XgoDuck', play=True)
        twist = deepcopy(cfg.commands['twist'].ranges)
        fixed = freeze_pose_targets(cfg)
        self.assertEqual([len(row['values']) for row in fixed], [4, 6])
        for name in ('head_pose', 'body_pose'):
            self.assertTrue(all(pair == (0., 0.) for pair in cfg.commands[name].ranges))
            self.assertEqual(cfg.commands[name].zero_command_prob, 1.)
        self.assertEqual(cfg.commands['twist'].ranges, twist)

    def native(self):
        from mjlab.envs.mdp import push_by_setting_velocity as native_push
        env = environment(native_push)
        velocity = torch.zeros((1, 6), device='cpu')
        derived = velocity.clone()
        asset = SimpleNamespace(data=SimpleNamespace(root_link_vel_w=derived))
        def write(value, env_ids):
            velocity[env_ids] = value
        asset.write_root_link_velocity_to_sim = write
        env.scene = {'robot': asset}
        env.sim = SimpleNamespace(forward=lambda: derived.copy_(velocity))
        return env, velocity, DisturbanceController(env, 42)

    def test_manual_push_waits_for_native_event_phase_and_writes_exact_delta(self):
        env, velocity, controller = self.native()
        delta = [.2, -.1, 0., 0., 0., .3]
        controller.set({'mode': 'pulse', 'name': 'push_robot', 'values': delta, 'command_id': 'cpu-pulse'})
        self.assertTrue(torch.equal(velocity, torch.zeros_like(velocity)))
        self.assertEqual(controller.state()[0]['pending_pulses'], 1)
        env.common_step_counter = 1
        env.event_manager.apply('interval', dt=.02)
        self.assertTrue(torch.allclose(velocity[0], torch.tensor(delta)))
        row = controller.state()[0]
        self.assertEqual(row['count'], 1)
        self.assertEqual(row['last']['delta'], delta)
        self.assertEqual(row['last']['sim_time'], .02)
        self.assertEqual(row['applied_command_id'], 'cpu-pulse')
        for _ in range(100):
            env.event_manager.apply('interval', dt=.02)
        self.assertEqual(controller.state()[0]['count'], 1)
        self.assertTrue(torch.allclose(velocity[0], torch.tensor(delta)))

    def test_multiple_native_kicks_refresh_derived_velocity_and_accumulate(self):
        env, velocity, controller = self.native()
        first, second = [.2, 0., 0., 0., 0., 0.], [0., -.1, 0., 0., 0., .3]
        controller.set({'mode': 'pulse', 'name': 'push_robot', 'values': first, 'command_id': 'cpu-first'})
        controller.advance(.02)
        controller.set({'mode': 'pulse', 'name': 'push_robot', 'values': second, 'command_id': 'cpu-second'})
        controller.advance(.02)
        expected = torch.tensor(first) + torch.tensor(second)
        self.assertTrue(torch.allclose(velocity[0], expected))
        self.assertTrue(torch.equal(env.scene['robot'].data.root_link_vel_w, velocity))
        self.assertEqual(controller.state()[0]['count'], 2)
        self.assertEqual(len(controller.state()[0]['recent']), 2)

    def test_periodic_schedule_uses_simulation_time_and_disable_stops_all_pushes(self):
        env, velocity, controller = self.native()
        controller.set({'mode': 'configure', 'name': 'push_robot', 'enabled': True, 'strength': [.2, .1, 0, 0, 0, 0], 'interval_s': [.1, .1], 'command_id': 'cpu-enable'})
        for step in range(1, 5):
            env.common_step_counter = step
            env.event_manager.apply('interval', dt=.02)
        self.assertEqual(controller.state()[0]['count'], 0)
        env.common_step_counter = 5
        env.event_manager.apply('interval', dt=.02)
        row = controller.state()[0]
        self.assertEqual(row['count'], 1)
        self.assertEqual(row['last']['source'], 'automatic')
        self.assertEqual(row['last']['control_step'], 5)
        self.assertLessEqual(abs(row['last']['delta'][0]), .2)
        self.assertLessEqual(abs(row['last']['delta'][1]), .1)
        self.assertEqual(row['last']['delta'][2:], [0., 0., 0., 0.])
        before = velocity.clone()
        controller.set({'mode': 'configure', 'name': 'push_robot', 'enabled': False, 'strength': [.2, .1, 0, 0, 0, 0], 'interval_s': [.1, .1], 'command_id': 'cpu-disable'})
        for _ in range(100):
            env.event_manager.apply('interval', dt=.02)
        self.assertTrue(torch.equal(velocity, before))
        self.assertEqual(controller.state()[0]['count'], 1)

    def test_reset_repeats_sampling_clears_pending_and_keeps_selected_settings(self):
        env, _, controller = self.native()
        body = {'mode': 'configure', 'name': 'push_robot', 'enabled': True, 'strength': [.2, .1, 0, 0, 0, .3], 'interval_s': [.1, .1], 'command_id': 'cpu-enable'}
        controller.set(body)
        controller.advance(.1)
        first = controller.state()[0]['last']['delta']
        controller.set({'mode': 'pulse', 'name': 'push_robot', 'values': [.1] * 6, 'command_id': 'cpu-pending', 'random': True})
        controller.reset(42)
        row = controller.state()[0]
        self.assertTrue(row['enabled'])
        self.assertEqual(row['count'], 0)
        self.assertEqual(row['pending_pulses'], 0)
        self.assertEqual(row['recent'], [])
        controller.advance(.1)
        self.assertEqual(controller.state()[0]['last']['delta'], first)
