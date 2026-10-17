"""Velocity telemetry on CPU tensors only; no environment, physics or renderer."""
import math
import unittest
from types import SimpleNamespace
from workers.velocity_metrics import VelocityAccumulator, relative_components
from workers.evaluation.diagnostics import VelocityErrorStatistics, velocity_diagnostics
from workers.training.velocity_metrics import RolloutVelocityMetrics

try:
    import torch
except ImportError:
    torch = None


class RelativeFormulaTests(unittest.TestCase):
    def test_signed_targets_and_near_zero_commands(self):
        self.assertEqual(relative_components([.2, -.4, 0], [.1, -.2, .1]), [.5, .5, None])
        self.assertEqual(relative_components([.049, -.05, math.nan], [1, -.025, 1]), [None, .5, None])


@unittest.skipIf(torch is None, 'Numerical checks use the shared runtime with CUDA hidden')
class VelocityTelemetryTests(unittest.TestCase):
    def tensor(self, value):
        return torch.tensor(value, dtype=torch.float64, device='cpu')

    def term(self, target, actual, kind='UniformVelocityCommand'):
        cls = type(kind, (), {'__module__': 'mjlab.tasks.velocity.mdp.velocity_command' if kind == 'UniformVelocityCommand' else 'mjlab_microduck.tasks.mdp'})
        term = cls()
        term.command = self.tensor(target)
        term.robot = SimpleNamespace(data=SimpleNamespace(root_link_lin_vel_b=self.tensor(actual), root_link_ang_vel_b=self.tensor(actual)))
        term.native_updates = 0
        def update():
            term.native_updates += 1
            return 'native result'
        term._update_metrics = update
        return term

    def environment(self, term, reset=None):
        return SimpleNamespace(command_manager=SimpleNamespace(active_terms=['twist'], get_term=lambda _: term),
                               common_step_counter=0, cfg=SimpleNamespace(auto_reset=True),
                               reset_buf=torch.tensor(reset or [False] * len(term.command), dtype=torch.bool))

    def test_mape_averages_individual_ratios_and_keeps_absolute_errors(self):
        metrics = VelocityAccumulator()
        metrics.add(self.tensor([[.2, -.4, 0], [.4, -.2, .01]]), self.tensor([[.1, -.2, .2], [.3, -.1, .1]]))
        values = metrics.log_values()
        self.assertAlmostEqual(values['tracking_mae_x'], .1)
        self.assertAlmostEqual(values['tracking_rmse_x'], .1)
        self.assertAlmostEqual(values['tracking_mape_x'], .375)
        self.assertAlmostEqual(values['tracking_rmspe_x'], math.sqrt((.5**2 + .25**2) / 2))
        self.assertEqual(values['tracking_relative_samples_x'], 2)
        self.assertEqual(values['tracking_relative_samples_yaw'], 0)
        self.assertNotIn('tracking_mape_yaw', values)
        self.assertAlmostEqual(values['tracking_mae_yaw'], .145)

    def test_threshold_boundary_and_nonfinite_samples_are_per_axis(self):
        metrics = VelocityAccumulator()
        metrics.add(self.tensor([[.05, .049, math.nan], [math.inf, -.05, .1]]), self.tensor([[.025, 1, 1], [0, -.025, math.inf]]))
        values = metrics.log_values()
        self.assertEqual(values['tracking_relative_samples_x'], 1)
        self.assertEqual(values['tracking_relative_samples_y'], 1)
        self.assertEqual(values['tracking_relative_samples_yaw'], 0)
        self.assertAlmostEqual(values['tracking_mape_x'], .5)
        self.assertAlmostEqual(values['tracking_mape_y'], .5)
        self.assertNotIn('tracking_mae_yaw', values)

    def test_planar_relative_error_uses_command_magnitude(self):
        metrics = VelocityAccumulator(include_planar=True)
        metrics.add(self.tensor([[.3, .4, .2]]), self.tensor([[.15, .2, .1]]))
        values = metrics.log_values()
        self.assertAlmostEqual(values['tracking_mae_xy'], .25)
        self.assertAlmostEqual(values['tracking_mape_xy'], .5)
        self.assertEqual(values['tracking_relative_samples_xy'], 1)

    def test_diagnostics_use_the_frozen_physics_snapshot_and_reset_statistics(self):
        from workers.evaluation.rendering import capture_snapshot
        term = self.term([[.2, -.4, 0]], [[.1, -.2, .1]])
        env = self.environment(term)
        data = SimpleNamespace(**{name: self.tensor([[]]) for name in ('qpos', 'qvel', 'act', 'ctrl', 'mocap_pos', 'mocap_quat', 'xfrc_applied', 'qfrc_applied', 'xpos')})
        data.time = self.tensor([.02])
        env.sim = SimpleNamespace(expanded_fields=[], mj_model=SimpleNamespace(), data=data)
        stats = VelocityErrorStatistics()
        stats.update(env)
        snapshot = capture_snapshot(env, stats)
        term.command[:] = 3
        term.robot.data.root_link_lin_vel_b[:] = 4
        row = velocity_diagnostics(snapshot)[0]
        self.assertEqual(row['target'], [.2, -.4, 0])
        self.assertEqual(row['relative_error'], [.5, .5, None])
        self.assertEqual(row['relative_mae'], [.5, .5, None])
        self.assertEqual(row['relative_samples'], [1, 1, 0])
        self.assertEqual(row['samples'], 1)
        self.assertEqual(row['relative_min_target'], [.05, .05, .05])
        self.assertAlmostEqual(row['mae'][2], .1)
        self.assertFalse(snapshot['tracking']['twist'].flags.writeable)
        from tests.test_studio import check_schema
        check_schema({'session_id': 'cpu-only', 'generation': 1, 'frame_seq': 1, 'episode': 1,
                      'control_step': 1, 'sim_time': .02, 'diagnostics': {'source': 'cpu test', 'velocity_tracking': [row]}}, 'visualization-frame')
        stats.reset()
        self.assertEqual(list(stats.tensors()), [])
        self.assertEqual(stats.counts, {})

    def test_camera_frames_do_not_add_relative_samples(self):
        term = self.term([[.2, -.4, .1]], [[.1, -.2, .05]])
        stats = VelocityErrorStatistics()
        stats.update(self.environment(term))
        snapshot = {'tracking': {'twist': self.tensor([.2, -.4, .1, .1, -.2, .05]).numpy()},
                    'tracking_stats': {name: value.numpy() for name, value in stats.tensors()}, 'tracking_samples': stats.counts.copy()}
        for _ in range(3):
            row = velocity_diagnostics(snapshot)[0]
            self.assertEqual(row['relative_samples'], [1, 1, 1])
        self.assertEqual(stats.counts['twist'], 1)

    def test_training_hook_keeps_native_update_and_skips_reset_and_duplicate_steps(self):
        term = self.term([[.2, 0, -.4], [.4, .2, .4]], [[.1, .1, -.2], [0, 0, 0]])
        env = self.environment(term, [False, True])
        metrics = RolloutVelocityMetrics(env)
        before = term.command.clone()
        self.assertEqual(term._update_metrics(), 'native result')
        self.assertEqual(metrics.accumulators, {})
        env.common_step_counter = 1
        term._update_metrics()
        term._update_metrics()
        self.assertEqual(term.native_updates, 3)
        self.assertTrue(torch.equal(term.command, before))
        values = metrics.accumulators['twist'].log_values()
        self.assertEqual(values['tracking_relative_samples_x'], 1)
        self.assertAlmostEqual(values['tracking_mae_x'], .1)
        self.assertAlmostEqual(values['tracking_mape_x'], .5)
        self.assertEqual(values['tracking_relative_samples_y'], 0)
        written = []
        writer = SimpleNamespace(add_scalar=lambda *args: written.append(args))
        metrics.write(writer, 5)
        self.assertIn(('Metrics/twist/tracking_mape_x', .5, 5), written)
        self.assertEqual(metrics.accumulators, {})
        env.common_step_counter = 2
        term.command[0, 0] = .4
        term.robot.data.root_link_lin_vel_b[0, 0] = .3
        term._update_metrics()
        next_values = metrics.accumulators['twist'].log_values()
        self.assertEqual(next_values['tracking_relative_samples_x'], 1)
        self.assertAlmostEqual(next_values['tracking_mape_x'], .25)

    def test_posture_flags_never_become_velocity_targets(self):
        term = self.term([[0, 0, 1]], [[0, 0, 0]], 'SitStandCommand')
        env = self.environment(term)
        metrics = RolloutVelocityMetrics(env)
        env.common_step_counter = 1
        term._update_metrics()
        self.assertEqual(metrics.accumulators, {})
        stats = VelocityErrorStatistics()
        stats.update(env)
        self.assertEqual(stats.counts, {})
