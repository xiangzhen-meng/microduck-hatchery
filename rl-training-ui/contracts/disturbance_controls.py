"""Pure request validation shared by HTTP transport and the physics worker."""
import math


def validate_disturbance(body, entries):
    entry = next((e for e in entries if e['name'] == body.get('name') and e['supported']), None)
    if entry is None:
        raise ValueError('当前任务未接入所选干扰调节')
    mode = body.get('mode')
    if mode not in ('configure', 'pulse'):
        raise ValueError('干扰操作无效')
    if 'random' in body and not isinstance(body['random'], bool):
        raise ValueError('随机推扰标识必须为布尔值')
    values = body.get('strength' if mode == 'configure' else 'values')
    if not isinstance(values, list) or len(values) != len(entry['fields']):
        raise ValueError('干扰维度不匹配')
    for value, field in zip(values, entry['fields']):
        low = 0 if mode == 'configure' or body.get('random') else field['range'][0]
        if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value) or not low <= value <= field['range'][1]:
            raise ValueError('干扰幅度超出允许范围')
    if mode == 'configure':
        if not isinstance(body.get('enabled'), bool):
            raise ValueError('周期干扰开关必须为布尔值')
        interval = body.get('interval_s')
        if not isinstance(interval, list) or len(interval) != 2 or any(isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v) for v in interval):
            raise ValueError('干扰间隔必须为两个有限秒数')
        low, high = entry['interval_limits_s']
        if not low <= interval[0] <= interval[1] <= high:
            raise ValueError('干扰间隔超出允许范围')
    return entry
