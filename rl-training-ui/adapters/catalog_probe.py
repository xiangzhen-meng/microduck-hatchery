"""CPU-only task registry introspection; no environment creation or training."""
import argparse
import dataclasses
import hashlib
import json
import math
from pathlib import Path

def scalar(v):
    if isinstance(v, (str, bool, int)) or v is None:
        return v
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if isinstance(v, (list, tuple)):
        return [scalar(x) for x in v]
    if isinstance(v, dict):
        return {str(k): scalar(x) for k, x in v.items()}
    return str(v)[:300]
p = argparse.ArgumentParser()
p.add_argument('--task')
args = p.parse_args()
import mjlab.tasks
import mjlab_microduck
from mjlab.tasks.registry import list_tasks, load_env_cfg, load_rl_cfg
package = Path(mjlab_microduck.__file__).resolve().parent
expected = Path.cwd() / 'src/mjlab_microduck'
if package != expected.resolve():
    raise RuntimeError('工作区源码导入路径不匹配：' + str(package))
h = hashlib.sha256()
for file in sorted((package / 'tasks').glob('*.py')):
    h.update(file.read_bytes())
revision = h.hexdigest()[:20]
all_tasks = list_tasks()
if not args.task:
    result = {'tasks': [{'task_id': x, 'title': x} for x in sorted(all_tasks, key=lambda x: ('MicroDuck' not in x, x))], 'source': 'workspace', 'catalog_revision': revision, 'import_path': str(package)}
else:
    if args.task not in all_tasks:
        raise ValueError('任务未注册')
    env = load_env_cfg(args.task)
    agent = load_rl_cfg(args.task)
    definitions = [('agent.run_name', '策略名称', 'string', None, None, False), ('agent.max_iterations', '计划轮数', 'integer', 1, None, False), ('env.scene.num_envs', '并行环境', 'integer', 1, None, False), ('agent.algorithm.learning_rate', '初始学习率', 'number', 1e-09, None, False), ('agent.num_steps_per_env', 'Rollout 长度', 'integer', 1, None, False), ('agent.algorithm.entropy_coef', '熵系数', 'number', 0, None, False), ('agent.algorithm.clip_param', 'PPO Clip', 'number', 0.001, 1, False), ('agent.seed', '随机种子', 'integer', 0, None, False), ('agent.algorithm.gamma', 'Gamma', 'number', 0, 1, True), ('agent.algorithm.lam', 'GAE Lambda', 'number', 0, 1, True), ('agent.algorithm.num_learning_epochs', '更新 Epoch', 'integer', 1, None, True), ('agent.algorithm.num_mini_batches', 'Mini-batch 数', 'integer', 1, None, True), ('agent.save_interval', '保存间隔', 'integer', 1, None, True), ('agent.algorithm.desired_kl', '目标 KL', 'number', 1e-09, None, True)]
    fields = []
    for path, label, kind, low, high, advanced in definitions:
        parts = path.split('.')
        value = {'agent': agent, 'env': env}[parts[0]]
        for key in parts[1:]:
            value = value[key] if isinstance(value, dict) else getattr(value, key)
        fields.append({'path': path, 'label': label, 'type': kind, 'default_value': scalar(value), 'editable': True, 'minimum': low, 'maximum': high, 'advanced': advanced})
    rewards = []
    for name, term in env.rewards.items():
        if term is None:
            continue
        f = term.func
        rewards.append({'name': name, 'label': name, 'group': '奖励', 'weight': scalar(term.weight), 'func': getattr(f, '__module__', '') + '.' + getattr(f, '__name__', str(f)), 'params': scalar(term.params), 'current_value': None, 'scheduled': any((name in repr(t) for t in env.curriculum.values()))})
    actor = agent.actor
    result = {'task_id': args.task, 'title': args.task, 'config_revision': revision + ':' + args.task, 'algorithm': agent.algorithm.class_name, 'network': ' → '.join((str(x) for x in actor.hidden_dims)) + ' · ' + actor.activation.upper(), 'fields': fields, 'rewards': rewards, 'source': 'workspace', 'source_notice': '任务注册默认值：load_env_cfg(task_id) / load_rl_cfg(task_id)。不是已运行实验的实际配置，也不包含训练命令的覆盖参数。源码：' + str(package), 'import_path': str(package)}
    from environment_description import selected_config, describe_environment
    from run_config import flatten
    values = flatten(selected_config(env, agent))
    result['environment'] = describe_environment(values, {key: 'load_env_cfg / ' + str(package) for key in values}, 'registered')
print('__RL_UI_JSON__' + json.dumps(result, ensure_ascii=False, allow_nan=False))
