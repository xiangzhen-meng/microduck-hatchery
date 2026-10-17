"""Descriptor-based policy-test reset contract; no simulation dependencies."""


def validate_task_reset(body, descriptor):
    pose_id = body.get('pose_id')
    if not isinstance(pose_id, str) or not descriptor:
        raise ValueError('当前任务未接入所选初始化姿态')
    pose = next((p for p in descriptor.get('poses', []) if p['id'] == pose_id), None)
    if pose is None:
        raise ValueError('初始化姿态不属于当前测试任务')
    return pose
