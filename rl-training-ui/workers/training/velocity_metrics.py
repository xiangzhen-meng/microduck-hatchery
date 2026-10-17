"""Optional Web-training telemetry. Reads the authoritative command/state only."""
from workers.command_types import command_kind
from workers.velocity_metrics import VelocityAccumulator


class RolloutVelocityMetrics:
    def __init__(self, environment):
        self.environment = environment
        self.accumulators = {}
        self.last_steps = {}
        for name in environment.command_manager.active_terms:
            term = environment.command_manager.get_term(name)
            if command_kind(term) != 'velocity':
                continue
            original_update = term._update_metrics

            def update(name=name, term=term, original_update=original_update):
                result = original_update()
                step = environment.common_step_counter
                if step > 0 and self.last_steps.get(name) != step:
                    import torch
                    self.last_steps[name] = step
                    data = term.robot.data
                    actual = torch.cat((data.root_link_lin_vel_b[:, :2], data.root_link_ang_vel_b[:, 2:3]), dim=-1)
                    # Auto-reset states are not the terminal step's velocities.
                    active = ~environment.reset_buf if environment.cfg.auto_reset else None
                    self.accumulators.setdefault(name, VelocityAccumulator(include_planar=True)).add(term.command, actual, active)
                return result

            # This native hook runs before command resampling, after sim.forward.
            term._update_metrics = update

    def write(self, writer, iteration):
        for name, accumulator in self.accumulators.items():
            for key, value in accumulator.log_values().items():
                writer.add_scalar('Metrics/' + name + '/' + key, value, iteration)
        self.accumulators.clear()
