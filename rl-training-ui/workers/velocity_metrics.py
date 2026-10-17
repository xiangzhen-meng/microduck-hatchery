"""Read-only velocity error statistics shared by evaluation and training workers.

Relative errors are ratios, not percentages. Near-zero commands are excluded;
statistics average each eligible sample's ratio rather than divide two averages.
No numerical dependency is imported by the HTTP process.
"""
import math

MINIMUM_TARGET = (.05, .05, .05)  # x/y: m/s; yaw: rad/s
MINIMUM_PLANAR_TARGET = .05  # magnitude of the x/y command, m/s


def relative_components(target, actual, minimum_target=MINIMUM_TARGET):
    result = []
    for command, velocity, minimum in zip(target, actual, minimum_target):
        if command is None or velocity is None or not math.isfinite(command) or not math.isfinite(velocity) or abs(command) < minimum:
            result.append(None)
        else:
            ratio = abs(velocity - command) / abs(command)
            result.append(ratio if math.isfinite(ratio) else None)
    return result


class VelocityAccumulator:
    def __init__(self, include_planar=False, minimum_target=MINIMUM_TARGET):
        self.include_planar = include_planar
        self.minimum_target = tuple(minimum_target)
        if len(self.minimum_target) != 3 or any(not math.isfinite(x) or x <= 0 for x in self.minimum_target):
            raise ValueError('相对误差的目标阈值必须为三个正数')
        self.sums = None

    def add(self, target, actual, active=None):
        import torch
        target, actual = target.detach().reshape(-1, 3), actual.detach().reshape(-1, 3)
        error = (actual - target).abs()
        denominator = target.abs()
        valid = torch.isfinite(target) & torch.isfinite(actual)
        minimum = target.new_tensor(self.minimum_target)
        if self.include_planar:
            error = torch.cat((error, torch.linalg.vector_norm(actual[:, :2] - target[:, :2], dim=-1, keepdim=True)), dim=-1)
            denominator = torch.cat((denominator, torch.linalg.vector_norm(target[:, :2], dim=-1, keepdim=True)), dim=-1)
            valid = torch.cat((valid, valid[:, :2].all(dim=-1, keepdim=True)), dim=-1)
            minimum = torch.cat((minimum, minimum.new_tensor([MINIMUM_PLANAR_TARGET])))
        if active is not None:
            valid = valid & active.reshape(-1, 1)
        eligible = valid & (denominator >= minimum)
        absolute = torch.where(valid, error, 0)
        relative = torch.where(eligible, error / denominator.clamp_min(minimum), 0)
        totals = torch.stack((absolute.sum(0), absolute.square().sum(0), valid.sum(0),
                              relative.sum(0), relative.square().sum(0), eligible.sum(0))).to(torch.float64)
        self.sums = totals if self.sums is None else self.sums + totals

    def tensors(self):
        """MAE, RMSE, MAPE, RMSPE, eligible counts, and per-axis thresholds."""
        import torch
        if self.sums is None:
            return None
        absolute, squared, count, relative, rel_squared, rel_count = self.sums
        absent = torch.full_like(count, float('nan'))
        mae = torch.where(count > 0, absolute / count.clamp_min(1), absent)
        rmse = torch.where(count > 0, (squared / count.clamp_min(1)).sqrt(), absent)
        mape = torch.where(rel_count > 0, relative / rel_count.clamp_min(1), absent)
        rmspe = torch.where(rel_count > 0, (rel_squared / rel_count.clamp_min(1)).sqrt(), absent)
        thresholds = count.new_tensor(self.minimum_target + ((MINIMUM_PLANAR_TARGET,) if self.include_planar else ()))
        return torch.cat((mae, rmse, mape, rmspe, rel_count, thresholds))

    def log_values(self):
        """One CPU transfer per rollout; undefined ratios are not written as zero."""
        packed = self.tensors()
        if packed is None:
            return {}
        size = 4 if self.include_planar else 3
        values = packed.cpu().tolist()
        result = {}
        for i, axis in enumerate(('x', 'y', 'yaw', 'xy')[:size]):
            for key, offset in (('tracking_mae', 0), ('tracking_rmse', size), ('tracking_mape', 2 * size), ('tracking_rmspe', 3 * size)):
                value = values[offset + i]
                if math.isfinite(value):
                    result[key + '_' + axis] = value
            result['tracking_relative_samples_' + axis] = int(values[4 * size + i])
            result['tracking_relative_min_target_' + axis] = values[5 * size + i]
        return result
