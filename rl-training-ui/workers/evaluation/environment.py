"""Current registered test environment, one authoritative physics world."""
from pathlib import Path
from mjlab.envs import ManagerBasedRlEnv
from mjlab.tasks.registry import load_env_cfg

def create_environment(spec):
    import mjlab_microduck
    expected = Path(spec['repo_path']) / 'src/mjlab_microduck'
    actual = Path(mjlab_microduck.__file__).resolve().parent
    if actual != expected.resolve(): raise RuntimeError('任务源码导入路径不匹配：' + str(actual))
    cfg = load_env_cfg(spec['task_id'], play=True)
    from adapters.model_tools import entity_model
    model = spec['model']
    if model.get('task_id') != spec['task_id']:
        raise ValueError('模型对应的测试任务不一致')
    # Keep the task's actuator, observations, terrain and all other entities.
    # A selected imported MJCF replaces only the validated robot specification.
    if model.get('xml_path'):
        entity_model(cfg, model['xml_path'])
    cfg.scene.num_envs = 1
    cfg.seed = spec['seed']
    cfg.auto_reset = False
    cfg.curriculum = {}
    cfg.recorders = {}
    from workers.evaluation.run_limits import ignore_episode_timeouts
    ignored = ignore_episode_timeouts(cfg) if spec['profile'].get('ignore_episode_timeouts', True) else []
    from workers.evaluation.disturbances import freeze_pose_targets
    freeze_pose_targets(cfg)
    cfg.viewer.width, cfg.viewer.height = spec['profile']['width'], spec['profile']['height']
    environment = ManagerBasedRlEnv(cfg=cfg, device=spec['device'], render_mode=None)
    environment._ui_ignored_episode_timeouts = ignored
    return environment
