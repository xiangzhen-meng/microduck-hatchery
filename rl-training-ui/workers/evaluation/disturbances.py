"""Controlled test disturbances at the native interval-event phase only.

All periodic events start disabled. Supported pushes use the task's original
velocity-kick function, not a second physics engine or a front-end pose change.
Initial/reset model randomization stays native and is reported separately.
"""
from copy import deepcopy
from collections import deque
import hashlib
import random
from contracts.disturbance_controls import validate_disturbance

AXES = ('x', 'y', 'z', 'roll', 'pitch', 'yaw')
PUSH_FUNCTION = 'mjlab.envs.mdp.events.push_by_setting_velocity'
LABELS = {'push_robot': '周期推扰', 'topple_push': '跌倒推扰'}


def freeze_pose_targets(cfg):
    """Keep observation dimensions; only the two removed pose targets become zero."""
    fixed = []
    for name in ('head_pose', 'body_pose'):
        term = cfg.commands.get(name)
        cls = getattr(term, 'class_type', None)
        native_cfg = (type(term).__module__, type(term).__name__) == ('mjlab_microduck.tasks.mdp', 'UniformPoseCommandCfg')
        if native_cfg or (cls and (cls.__module__, cls.__name__) == ('mjlab_microduck.tasks.mdp', 'UniformPoseCommand')):
            term.ranges = tuple((0., 0.) for _ in term.ranges)
            term.zero_command_prob = 1.
            fixed.append({'name': name, 'values': [0.] * len(term.ranges)})
    return fixed


class DisturbanceController:
    def __init__(self, environment, seed):
        self.env = environment
        self.manager = environment.event_manager
        self.entries = {}
        self.other_events = []
        for mode, names in self.manager.active_terms.items():
            for name in names:
                cfg = self.manager.get_term_cfg(name)
                func = cfg.func
                function = getattr(func, '__module__', '') + '.' + getattr(func, '__name__', type(func).__name__)
                if mode != 'interval':
                    self.other_events.append({'name': name, 'mode': mode, 'function': function})
                    continue
                supported = function == PUSH_FUNCTION
                ranges = cfg.params.get('velocity_range', {}) if supported else {}
                fields = [{'key': key, 'label': 'Δ' + key, 'unit': 'm/s' if i < 3 else 'rad/s',
                           'range': [-max(3. if i < 3 else 6., *(abs(v) for v in ranges.get(key, (0, 0)))),
                                     max(3. if i < 3 else 6., *(abs(v) for v in ranges.get(key, (0, 0))))],
                           'original_range': list(ranges.get(key, (0., 0.)))} for i, key in enumerate(AXES)] if supported else []
                info = {'name': name, 'label': LABELS.get(name, name), 'function': function,
                        'kind': 'velocity_kick' if supported else 'unsupported', 'supported': supported,
                        'coordinate_frame': 'world', 'fields': fields,
                        'original_interval_s': list(cfg.interval_range_s), 'interval_limits_s': [.05, 120.],
                        'original_strength': [max(abs(v) for v in f['original_range']) for f in fields]}
                self.entries[name] = {'info': info, 'cfg': cfg, 'params': deepcopy(cfg.params),
                                      'strength': info['original_strength'].copy(), 'interval_s': info['original_interval_s'].copy(),
                                      'enabled': False, 'pending': [], 'applied_command_id': None}
        self.reset(seed)
        original_apply = self.manager.apply

        def apply(mode, *args, **kwargs):
            if mode == 'interval':
                dt = kwargs.get('dt', args[1] if len(args) > 1 else None)
                if dt is None:
                    raise ValueError('周期干扰需要控制步长')
                self.advance(dt)
                return
            return original_apply(mode, *args, **kwargs)

        self.manager.apply = apply

    def descriptors(self):
        return [deepcopy(e['info']) for e in self.entries.values()]

    def reset(self, seed):
        for name, entry in self.entries.items():
            digest = hashlib.sha256((str(seed) + ':' + name).encode()).digest()
            entry['rng'] = random.Random(int.from_bytes(digest[:8], 'big'))
            entry['clock_rng'] = random.Random(int.from_bytes(digest[8:16], 'big'))
            entry['remaining'] = entry['clock_rng'].uniform(*entry['interval_s'])
            entry['count'] = 0
            entry['last'] = None
            entry['recent'] = deque(maxlen=8)
            entry['pending'].clear()

    def set(self, body):
        validate_disturbance(body, self.descriptors())
        entry = self.entries[body['name']]
        if body['mode'] == 'configure':
            entry['enabled'] = body['enabled']
            entry['strength'] = body['strength'].copy()
            entry['interval_s'] = body['interval_s'].copy()
            entry['remaining'] = entry['clock_rng'].uniform(*entry['interval_s'])
            entry['applied_command_id'] = body['command_id']
        else:
            if len(entry['pending']) >= 8:
                raise ValueError('待施加干扰已满，请先运行或单步')
            entry['pending'].append((body['values'].copy(), body['command_id'], body.get('random', False)))

    def advance(self, dt):
        for entry in self.entries.values():
            if entry['pending']:
                values, command_id, sampled = entry['pending'].pop(0)
                if sampled:
                    values = [entry['rng'].uniform(-v, v) for v in values]
                self._fire(entry, values, 'manual', command_id)
            if not entry['enabled']:
                continue
            entry['remaining'] -= dt
            if entry['remaining'] <= 1e-6:
                values = [entry['rng'].uniform(-v, v) for v in entry['strength']]
                self._fire(entry, values, 'automatic', None)
                entry['remaining'] = entry['clock_rng'].uniform(*entry['interval_s'])

    def _fire(self, entry, values, source, command_id):
        import torch
        params = dict(entry['params'], velocity_range={axis: (value, value) for axis, value in zip(AXES, values)})
        ids = torch.arange(self.env.num_envs, device=self.env.device)
        entry['cfg'].func(self.env, ids, **params)
        level = getattr(entry['cfg'].func, 'recompute', None)
        if level is not None and int(level) > 0:
            self.env.sim.recompute_constants(level)
        # The native kick writes qvel, while root velocities read derived cvel.
        # Refresh derivatives without stepping, before another kick/observation.
        self.env.sim.forward()
        entry['count'] += 1
        if command_id:
            entry['applied_command_id'] = command_id
        entry['last'] = {'source': source, 'control_step': self.env.common_step_counter,
                         'sim_time': self.env.common_step_counter * self.env.step_dt,
                         'delta': values.copy(), 'command_id': command_id}
        entry['recent'].append(deepcopy(entry['last']))

    def state(self):
        return [{'name': name, 'enabled': e['enabled'], 'strength': e['strength'].copy(), 'interval_s': e['interval_s'].copy(),
                 'count': e['count'], 'next_in_s': max(0., e['remaining']) if e['enabled'] else None,
                 'pending_pulses': len(e['pending']), 'applied_command_id': e['applied_command_id'], 'last': deepcopy(e['last']), 'recent': list(deepcopy(e['recent']))}
                for name, e in self.entries.items()]
