"""Explicit test protocol, independent of historical training state."""
from server.domain import ApiError

PROFILE = {'profile_id': 'registered-play-v1', 'revision': 2, 'name': '任务原生测试场景',
           'environment_source': 'load_env_cfg(task_id, play=True)', 'num_envs': 1,
           'deterministic_policy': True, 'auto_reset': False, 'ignore_episode_timeouts': True,
           'overrides': ['单环境', '固定 seed', '课程关闭并从测试初始计数 0 开始', '保留任务原生命令、事件、噪声、执行器和物理配置', '忽略训练回合超时，真实失败后暂停并保留状态', '默认持续观察，手动暂停或停止', '关闭训练记录器'],
           'default_sim_seconds': None, 'max_sim_seconds': None, 'max_wall_seconds': None,
           'width': 960, 'height': 540, 'display_fps': 30, 'image_format': 'jpeg', 'jpeg_quality': 82}

class EvaluationProfileService:
    def __init__(self, catalog):
        self.catalog = catalog

    def get(self, wid, tid, profile_id):
        if profile_id != PROFILE['profile_id']:
            raise ApiError(422, 'profile_missing', '测试协议不存在')
        if tid not in [x['task_id'] for x in self.catalog.list(wid)['tasks']]:
            raise ApiError(422, 'task_missing', '请选择这个工作区实际注册的测试任务')
        return dict(PROFILE, task_id=tid)
