"""Deploy the saved actor and its normalization, without constructing a learner."""
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
import torch
import yaml
from mjlab.rl import RslRlVecEnvWrapper
from rsl_rl.models import MLPModel, RNNModel, CNNModel
from rsl_rl.utils import resolve_callable, resolve_obs_groups

class ConfigLoader(yaml.SafeLoader):
    pass
ConfigLoader.add_constructor('tag:yaml.org,2002:python/tuple', lambda loader, node: loader.construct_sequence(node))

POLICY_FIELDS = ('actor', 'obs_groups', 'clip_actions')

def saved_policy_config(path):
    if not path.exists():
        return {}
    loader = ConfigLoader(path.read_text())
    try:
        node = loader.get_single_node()
        if not isinstance(node, yaml.MappingNode):
            raise ValueError('agent.yaml 需要为参数字典')
        # Compose the document, but never construct unused training objects or
        # Python tags in algorithm/critic/optimizer configuration sections.
        return {key.value: loader.construct_object(value, deep=True)
                for key, value in node.value
                if isinstance(key, yaml.ScalarNode) and key.value in POLICY_FIELDS}
    finally:
        loader.dispose()

def actor_weights(checkpoint):
    if not isinstance(checkpoint, Mapping):
        raise ValueError('所选 .pt 不是包含 actor 权重的模型 checkpoint')
    state = checkpoint.get('actor_state_dict')
    if state is None and isinstance(checkpoint.get('model_state_dict'), Mapping):
        # Same legacy key mapping used by the official mjlab checkpoint loader.
        state = {}
        for key, value in checkpoint['model_state_dict'].items():
            if key.startswith('actor.'):
                state[key.replace('actor.', 'mlp.', 1)] = value
            elif key.startswith('actor_obs_normalizer.'):
                state[key.replace('actor_obs_normalizer.', 'obs_normalizer.', 1)] = value
            elif key in ('std', 'log_std'):
                state[key] = value
    if not isinstance(state, Mapping) or not state:
        raise ValueError('所选 .pt 未保存可加载的 actor 策略权重')
    state = dict(state)
    for old, new in (('std', 'distribution.std_param'), ('log_std', 'distribution.log_std_param')):
        if old in state:
            state[new] = state.pop(old)
    return state

def load_policy(environment, spec, directory):
    path = Path(directory) / 'agent.yaml'
    saved = saved_policy_config(path)
    # Training algorithm, teachers, critic, optimizers and assessment hooks are
    # deliberately outside deployment. Only the actor's input/output contract matters.
    fallback = [key for key in POLICY_FIELDS if key not in saved]
    if fallback:
        from mjlab.tasks.registry import load_rl_cfg
        registered = asdict(load_rl_cfg(spec['task_id']))
    else:
        registered = {}
    config = {key: deepcopy(saved[key] if key in saved else registered.get(key)) for key in POLICY_FIELDS}
    actor_config = deepcopy(config['actor'])
    actor_cls = resolve_callable(actor_config.pop('class_name'))
    if actor_cls not in (MLPModel, RNNModel, CNNModel):
        raise ValueError('不支持的策略网络类型：' + str(config['actor'].get('class_name')))
    # Keep the official model constructor's optional-parameter conventions.
    for key in ('cnn_cfg', 'distribution_cfg'):
        if actor_config.get(key) is None:
            actor_config.pop(key, None)
    if actor_config.get('rnn_type') is None:
        for key in ('rnn_type', 'rnn_hidden_dim', 'rnn_num_layers'):
            actor_config.pop(key, None)
    wrapped = RslRlVecEnvWrapper(environment, clip_actions=config.get('clip_actions'))
    observations = wrapped.get_observations()
    groups = config.get('obs_groups') or {}
    groups = resolve_obs_groups(observations, {'actor': deepcopy(groups.get('actor'))} if 'actor' in groups else {}, ['actor'])
    policy = actor_cls(observations, groups, 'actor', wrapped.num_actions, **actor_config).to(spec['device'])
    # Read unused training tensors on CPU; only actor weights enter the model.
    checkpoint = torch.load(Path(directory) / 'policy.pt', map_location='cpu', weights_only=False)
    policy.load_state_dict(actor_weights(checkpoint), strict=True)
    policy.eval()
    policy.requires_grad_(False)
    # This is a new observation session, independent of training counters.
    environment.common_step_counter = 0
    environment.reset(seed=spec['seed'])
    policy.reset()
    return wrapped, policy, {'source': 'params/agent.yaml' if path.exists() else 'registered task configuration',
                            'loader': 'actor-only',
                            'registered_fallback_fields': fallback, 'clip_actions': config.get('clip_actions'),
                            'actor': config['actor'], 'obs_groups': groups, 'strict_load': True,
                            'saved_normalization': bool(config['actor'].get('obs_normalization')), 'deterministic': True}
