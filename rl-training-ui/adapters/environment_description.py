"""Describe selected environment data without creating an environment or executing terms."""
import dataclasses
import math


LABELS = {
    'twist': '速度跟随', 'head_pose': '头部姿态', 'body_pose': '身体姿态',
    'standing_envs': '站立比例', 'action_rate_weight': '动作平滑权重',
    'head_pose_range': '头部姿态范围', 'body_pose_range': '身体姿态范围',
    'com_range': '重心扰动', 'head_com_range': '头部重心扰动',
    'head_pose_bias_weight': '头部姿态偏差权重', 'push_robot': '外部推扰',
    'topple_push_range': '抗推扰', 'prone_init_prob': '起身初始化',
    'fell_over_disable': '跌倒终止条件', 'fell_over': '跌倒',
    'time_out': '回合超时', 'out_of_terrain_bounds': '地形越界',
    'nan_state': '无效状态', 'randomize_com': '重心随机化',
    'randomize_head_com': '头部重心随机化', 'random_prone_init': '初始姿态',
    'lin_vel_x': '前后速度 x', 'lin_vel_y': '侧向速度 y', 'ang_vel_z': '转向速度 yaw',
    'heading': '目标朝向', 'resampling_time_range': '命令重采样间隔',
    'rel_standing_envs': '站立比例', 'rel_forward_envs': '前进比例',
    'rel_turn_in_place_envs': '原地转向比例', 'rel_heading_envs': '朝向模式比例',
    'rel_world_envs': '世界坐标模式比例', 'zero_command_prob': '零命令概率',
    'init_velocity_prob': '初速度采样概率', 'heading_command': '朝向控制',
    'heading_control_stiffness': '朝向控制系数', 'ranges': '范围',
    'velocity_range': '速度扰动范围', 'position_range': '位置范围',
    'limit_angle': '姿态角阈值', 'min_height': '最低高度', 'std': '跟随容差 std',
    'prone_prob': '趴卧比例', 'face_down_prob': '面朝下比例', 'crouch_prob': '蹲伏比例',
    'side_prob': '侧卧比例', 'spawn_height': '初始高度', 'weight': '奖励权重',
    'range': '扰动幅度', 'lin_vel_range': '线速度上限', 'ang_vel_range': '转向速度上限',
    'sit_prob': '坐下概率', 'ramp_s': '坐站切换时间', 'sit_z': '坐姿目标高度', 'stand_z': '站姿目标高度',
    'base_com': '初始重心', 'encoder_bias': '编码器偏置', 'foot_friction': '足底摩擦',
    'randomize_armature': '关节转子惯量随机化', 'randomize_joint_friction': '关节摩擦随机化',
    'randomize_mass_inertia': '质量与惯量随机化', 'reset_base': '初始基座状态',
    'reset_robot_joints': '初始关节状态', 'reset_action_history': '清空动作历史',
    'expand_bam_friction_fields': 'BAM 摩擦参数', 'operation': '随机化方式',
    'bias_range': '偏置范围', 'scale_range': '缩放范围', 'alpha_range': '惯量缩放范围',
    'shared_random': '共享随机数', 'pose_range': '姿态范围',
    'fallen_tax_weight': '跌倒惩罚权重', 'recovery_success_weight': '起身成功权重',
    'com_upward_weight': '重心上升权重', 'limb_impact_weight': '四肢冲击保护',
    'head_impact_weight': '头部冲击保护', 'trunk_impact_weight': '躯干冲击保护',
    'servo_acc_spike_weight': '执行器加速度保护', 'servo_stall_weight': '执行器堵转保护',
    'gentle_rise_weight': '平缓起身权重', 'terrain_levels': '地形难度',
}
UNITS = {'lin_vel_x': 'm/s', 'lin_vel_y': 'm/s', 'ang_vel_z': 'rad/s',
         'heading': 'rad', 'resampling_time_range': 's', 'limit_angle': 'rad',
         'min_height': 'm', 'spawn_height': 'm', 'position_range': 'm'}
UNITS.update({'ramp_s': 's', 'sit_z': 'm', 'stand_z': 'm'})


def plain(value, depth=0):
    """Only selected configuration sections are serialized, never robot assets."""
    if depth > 16:
        return None
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if callable(value):
        return {'callable': getattr(value, '__module__', '') + '.' + getattr(value, '__name__', type(value).__name__)}
    if dataclasses.is_dataclass(value):
        return {f.name: plain(getattr(value, f.name), depth + 1) for f in dataclasses.fields(value)}
    if isinstance(value, dict):
        return {str(k): plain(v, depth + 1) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [plain(v, depth + 1) for v in value]
    return None


def selected_config(env, agent):
    selected = {name: plain(getattr(env, name, None)) for name in
                ('commands', 'curriculum', 'events', 'terminations', 'metrics', 'episode_length_s', 'decimation')}
    selected['scene'] = {'terrain': plain(getattr(env.scene, 'terrain', None))}
    selected['sim'] = {'mujoco': {'timestep': getattr(getattr(env.sim, 'mujoco', None), 'timestep', None)}}
    return {'env': selected, 'agent': {'num_steps_per_env': agent.num_steps_per_env}}


def tree(values, prefix):
    result = {}
    for key, value in values.items():
        if not key.startswith(prefix + '.'):
            continue
        parts = key[len(prefix) + 1:].split('.')
        parent = result
        for part in parts[:-1]:
            if not isinstance(parent.get(part), dict):
                parent[part] = {}
            parent = parent[part]
        parent[parts[-1]] = value
    return result


def rows(values, sources, prefix, allowed=None):
    result = []
    for path, value in values.items():
        if not path.startswith(prefix + '.') or value is None:
            continue
        key = path[len(prefix) + 1:]
        if allowed is not None and key not in allowed:
            continue
        if any(part in key.split('.') for part in ('func', 'asset_cfg', 'debug_vis', 'viz', 'class_type')):
            continue
        result.append({'path': path, 'label': LABELS.get(key, LABELS.get(key.split('.')[-1], key)),
                       'value': value, 'unit': UNITS.get(key.split('.')[-1], ''), 'source': sources.get(path)})
    return result


def number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def stage_projection(function, stage):
    """Known MicroDuck term return semantics. Unknown functions stay unconfirmed."""
    if function == 'reward_weight': return number(stage.get('weight'))
    if function == 'standing_envs_curriculum': return number(stage.get('rel_standing_envs'))
    if function == 'velocity_tracking_std_curriculum': return number(stage.get('std'))
    if function == 'velocity_command_ranges_curriculum': return number(stage.get('lin_vel_range'))
    if function == 'com_range_curriculum': return number(stage.get('range'))
    if function == 'face_down_prob_curriculum': return number(stage.get('prob'))
    if function == 'push_curriculum':
        bounds = stage.get('velocity_range', {}).get('x')
        if isinstance(bounds, list) and bounds and all(number(x) is not None for x in bounds):
            return max(abs(x) for x in bounds)
    if function == 'pose_command_range_curriculum':
        ranges = stage.get('ranges')
        if isinstance(ranges, list) and ranges and all(isinstance(r, list) and r and all(number(x) is not None for x in r) for r in ranges):
            return max(abs(x) for r in ranges for x in r)
    if function == 'wheel_friction_curriculum':
        ranges = stage.get('ranges')
        if isinstance(ranges, list) and ranges: return number(ranges[0])
    # Generic event/termination terms return their first parameter. Serialized
    # JSON may reorder keys, so using the saved dict order would invent a stage.
    return None


def curricula(values, sources):
    result = []
    for name, term in tree(values, 'env.curriculum').items():
        if not isinstance(term, dict):
            continue
        func = term.get('func')
        func = func.get('callable', '') if isinstance(func, dict) else func or ''
        basename = str(func).split('.')[-1]
        params = term.get('params') or {}
        if not isinstance(params, dict): params = {}
        indexed = str(func) == 'mjlab_microduck.tasks.mdp.recovery_teacher_curriculum'
        schedules = [(k, v) for k, v in params.items() if
                     (k == 'stages' if indexed else k.endswith('_stages')) and isinstance(v, list)]
        stages = []
        steps_per_round = number(values.get('agent.num_steps_per_env'))
        for key, schedule in schedules:
            for position, stage in enumerate(schedule):
                if not isinstance(stage, dict): continue
                step = number(stage.get('step'))
                if step is None and not indexed: continue
                stages.append({'index': position + 1 if indexed else len(stages) + 1, 'step': step,
                               'nominal_iteration': step / steps_per_round if step is not None and steps_per_round and steps_per_round > 0 else None,
                               'values': {k: v for k, v in stage.items() if k != 'step'},
                               'logged_value': position if indexed else stage_projection(basename, stage) if str(func).startswith('mjlab_microduck.tasks.mdp.') else None,
                               'path': 'env.curriculum.' + name + '.params.' + key,
                               'source': sources.get('env.curriculum.' + name + '.params.' + key)})
        target = params.get('command_name') or params.get('reward_name') or params.get('event_name') or params.get('term_name')
        log_labels = {'reward_weight': ('当前权重', ''), 'standing_envs_curriculum': ('站立比例', 'ratio'),
                      'push_curriculum': ('x 方向扰动上限', 'm/s'), 'com_range_curriculum': ('重心扰动幅度', 'm'),
                      'velocity_command_ranges_curriculum': ('线速度上限', 'm/s'),
                      'velocity_tracking_std_curriculum': ('跟随容差 std', ''),
                      'pose_command_range_curriculum': ('各轴最大范围幅值', ''),
                      'wheel_friction_curriculum': ('摩擦范围下限', '')}
        metric_label, unit = log_labels.get(basename, ('课程返回值', ''))
        if indexed:
            metric_label = '阶段编号（从 0 开始）'
        if basename == 'pose_command_range_curriculum' and target == 'head_pose':
            unit = 'rad'
        terrain_course = basename == 'terrain_levels_vel'
        dict_terrain = terrain_course and str(func).startswith('mjlab.tasks.velocity.')
        if terrain_course:
            metric_label, unit = ('平均地形等级', '')
        comparison = '>=' if basename in ('pose_command_range_curriculum', 'event_param_curriculum', 'termination_param_curriculum') else '>' if basename in log_labels else None
        result.append({'name': name, 'label': '地形难度' if terrain_course else LABELS.get(name, LABELS.get(target, name)),
                       'function': str(func), 'target': target, 'stages': stages,
                       'kind': 'indexed' if indexed else 'schedule' if stages else 'adaptive', 'comparison': comparison,
                       'metric_tag': 'Curriculum/' + name + ('/stage' if indexed else '/mean' if dict_terrain else ''), 'metric_label': metric_label, 'unit': unit,
                       'adaptive_stage_label': '平均等级' if terrain_course else None,
                       'params': params, 'source': sources.get('env.curriculum.' + name + '.func.callable', sources.get('env.curriculum.' + name + '.func'))})
    return result


def describe_environment(values, sources=None, origin='saved'):
    sources = sources or {}
    terrain = tree(values, 'env.scene.terrain')
    generator = terrain.get('terrain_generator')
    terrain_fields = rows(values, sources, 'env.scene.terrain', {
        'terrain_type', 'env_spacing', 'terrain_generator.difficulty_range',
        'terrain_generator.num_rows', 'terrain_generator.num_cols', 'terrain_generator.size',
        'terrain_generator.horizontal_scale', 'terrain_generator.vertical_scale',
        'terrain_generator.curriculum', 'max_init_terrain_level' if isinstance(generator, dict) else ''})
    labels = {'terrain_type': '地形类型', 'env_spacing': '环境间距', 'difficulty_range': '地形难度范围',
              'num_rows': '地形等级数', 'num_cols': '地形列数', 'size': '地形尺寸',
              'horizontal_scale': '水平分辨率', 'vertical_scale': '高度分辨率',
              'curriculum': '地形课程', 'max_init_terrain_level': '初始最大地形等级'}
    for row in terrain_fields:
        row['label'] = labels.get(row['path'].split('.')[-1], row['label'])
        if row['path'].split('.')[-1] in ('env_spacing', 'size', 'horizontal_scale', 'vertical_scale'):
            row['unit'] = 'm'
    roughness = []
    if isinstance(generator, dict):
        for name, term in (generator.get('sub_terrains') or {}).items():
            if not isinstance(term, dict): continue
            roughness.append({'name': name, 'fields': rows(values, sources, 'env.scene.terrain.terrain_generator.sub_terrains.' + name,
                {'proportion', 'height_range', 'noise_range', 'slope_range', 'step_height_range', 'step_width', 'obstacle_height_range', 'amplitude_range', 'frequency_range'})})
    commands = []
    for name, term in tree(values, 'env.commands').items():
        if not isinstance(term, dict): continue
        posture = 'sit_prob' in term
        commands.append({'name': name, 'label': '坐下 / 站立' if posture else LABELS.get(name, name),
                         'fields': rows(values, sources, 'env.commands.' + name, {
                             'ranges', 'ranges.lin_vel_x', 'ranges.lin_vel_y', 'ranges.ang_vel_z', 'ranges.heading',
                             'resampling_time_range', 'rel_standing_envs', 'rel_forward_envs', 'rel_heading_envs',
                             'rel_turn_in_place_envs', 'rel_world_envs', 'zero_command_prob', 'init_velocity_prob',
                             'heading_command', 'heading_control_stiffness', 'sit_prob', 'ramp_s', 'sit_z', 'stand_z', 'standing_height', 'sitting_height'} -
                             ({'ranges.lin_vel_x', 'ranges.lin_vel_y', 'ranges.ang_vel_z'} if posture else set()))})
    events = []
    for name, term in tree(values, 'env.events').items():
        if not isinstance(term, dict): continue
        fields = rows(values, sources, 'env.events.' + name + '.params')
        # Asset selectors and expanded joint/body arrays are implementation data.
        fields = [f for f in fields if not any(p in f['path'].split('.') for p in ('body_ids', 'joint_ids', 'geom_ids', 'body_names', 'joint_names', 'geom_names'))]
        events.append({'name': name, 'label': LABELS.get(name, name), 'mode': term.get('mode'),
                       'interval': term.get('interval_range_s'), 'fields': fields})
    terminations = []
    for name, term in tree(values, 'env.terminations').items():
        if isinstance(term, dict):
            terminations.append({'name': name, 'label': LABELS.get(name, name), 'time_out': bool(term.get('time_out')),
                                 'fields': rows(values, sources, 'env.terminations.' + name + '.params')})
    timing = rows(values, sources, 'env', {'episode_length_s', 'decimation', 'sim.mujoco.timestep'})
    for row in timing:
        row['label'] = {'episode_length_s': '最长回合时长', 'decimation': '控制步子步数', 'timestep': '物理时间步'}.get(row['path'].split('.')[-1], row['label'])
        row['unit'] = '' if row['path'].endswith('decimation') else 's'
    return {'schema_version': 1, 'origin': origin,
            'available': any(k.startswith('env.') for k in values),
            'source_files': sorted({v for k, v in sources.items() if k.startswith('env.') and isinstance(v, str)}),
            'terrain': {'type': terrain.get('terrain_type'), 'fields': terrain_fields, 'roughness': roughness},
            'timing': timing, 'commands': commands, 'events': events,
            'terminations': terminations, 'curricula': curricula(values, sources)}
