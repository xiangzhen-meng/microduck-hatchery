"""Task-specific starts through the task's existing reset event, in native order.

Only sampling probabilities change. Heights, joint poses, model limits and
reset randomization remain owned by the selected workspace. No physics step,
assisting force, or generic qpos rewrite is introduced here.
"""
from copy import deepcopy
from contracts.task_resets import validate_task_reset

_MDP = 'mjlab_microduck.tasks.mdp'
_TEACHER = [('standing', '站姿'), ('sitting', '坐姿'), ('front', '趴姿'),
            ('back_left', '左侧背倾'), ('back_right', '右侧背倾'), ('back_flat', '近平背')]
_GROUND = [('standing', '站姿'), ('sitting', '坐姿'), ('front', '趴姿'), ('back', '仰卧')]
_MIXED = [('standing', '站姿'), ('front', '趴姿'), ('back', '仰卧'), ('crouch', '深蹲')]


class TaskResetController:
    def __init__(self, environment, task_id):
        self.env = environment
        self.descriptor = None
        self.pose_id = 'task-default'
        self.applied_command_id = None
        # A ground reset also exists in BallKick and SitStand. It does not make
        # those tasks recovery policies. Both the task family and native event
        # implementation must match a verified adapter.
        if not task_id.startswith(('Mjlab-StandUp-', 'Mjlab-VelStand-', 'Mjlab-Roller-StandUp-')):
            return
        manager = environment.event_manager
        matches = []
        for name in manager.active_terms.get('reset', []):
            cfg = manager.get_term_cfg(name)
            if (getattr(cfg.func, '__module__', ''), getattr(cfg.func, '__name__', '')) in {
                (_MDP, 'recovery_teacher_reset'), (_MDP, 'set_random_ground_state'),
                (_MDP, 'xgoduck_mixed_reset'), (_MDP, 'maybe_set_random_prone_orientation'),
            }:
                matches.append((name, cfg))
        if len(matches) != 1:
            return
        name, cfg = matches[0]
        function = cfg.func
        self.kind = function.__name__
        if self.kind == 'recovery_teacher_reset':
            if not cfg.params.get('stages') or not cfg.params.get('catalog_path'):
                return
            poses = _TEACHER
        elif self.kind == 'set_random_ground_state':
            poses = _GROUND
        else:
            poses = _MIXED + ([('side', '侧卧（左右随机）')] if self.kind == 'xgoduck_mixed_reset' else [])
        self.descriptor = {
            'event_name': name, 'source': _MDP + '.' + self.kind,
            'poses': [{'id': 'task-default', 'label': '任务原生起点'}] +
                     [{'id': key, 'label': label} for key, label in poses],
            'quick_poses': ['front', 'standing'],
            'notice': '初始化会重置回合并暂停；姿态、关节与高度来自当前任务。点击运行观察恢复效果。',
        }

        def reset_event(env, env_ids, **params):
            # Called by EventManager exactly where the original event occurred;
            # later reset terms and observation/actuator history still run.
            return function(env, env_ids, **self._parameters(params))

        cfg.func = reset_event

    def _parameters(self, params):
        if self.pose_id == 'task-default':
            return params
        result = dict(params)
        pose = self.pose_id
        if self.kind == 'recovery_teacher_reset':
            # Keep every stage and angle pool. Native play selects the final
            # stage, including its geometry-cleared catalog and joint order.
            stages = deepcopy(params['stages'])
            index = [key for key, _ in _TEACHER].index(pose)
            for stage in stages:
                stage['probabilities'] = [float(i == index) for i in range(6)]
            result['stages'] = stages
        elif self.kind == 'set_random_ground_state':
            keys = {'front': 'face_down_prob', 'back': 'face_up_prob',
                    'sitting': 'sitting_prob', 'standing': 'standing_prob'}
            result.update({key: float(pose == selected) for selected, key in keys.items()})
        else:
            result.update(prone_prob=float(pose in ('front', 'back', 'side')),
                          face_down_prob=float(pose != 'back'), crouch_prob=float(pose == 'crouch'))
            if self.kind == 'xgoduck_mixed_reset':
                result['side_prob'] = float(pose == 'side')
        return result

    def reset(self, seed, pose_id=None, command_id=None):
        if pose_id is not None:
            validate_task_reset({'pose_id': pose_id}, self.descriptor)
        previous = self.pose_id
        self.pose_id = previous if pose_id is None else pose_id
        try:
            self.env.reset(seed=seed)
        except Exception:
            self.pose_id = previous
            raise
        self.applied_command_id = command_id

    def state(self):
        if not self.descriptor:
            return None
        pose = validate_task_reset({'pose_id': self.pose_id}, self.descriptor)
        return dict(pose, applied_command_id=self.applied_command_id)
