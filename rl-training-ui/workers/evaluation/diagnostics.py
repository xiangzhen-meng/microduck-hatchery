"""Read existing manager results. Never call reward/termination functions again."""
import math
from workers.evaluation.commands import command_kind
from workers.velocity_metrics import VelocityAccumulator, MINIMUM_TARGET, relative_components

def velocity_terms(environment):
    manager=getattr(environment,'command_manager',None)
    if manager is None:return
    for name in manager.active_terms:
        term=manager.get_term(name)
        if command_kind(term)=='velocity':yield name,term

def velocity_actual(term):
    import torch
    data=term.robot.data
    return torch.cat((data.root_link_lin_vel_b[0,:2],data.root_link_ang_vel_b[0,2:3])).detach()

class VelocityErrorStatistics:
    """Every physics control step counts once; display/camera frames never count."""
    def __init__(self):self.reset()
    def reset(self):self.values={};self.counts={}
    def update(self,environment):
        for name,term in velocity_terms(environment):
            self.values.setdefault(name,VelocityAccumulator()).add(term.command[0],velocity_actual(term))
            self.counts[name]=self.counts.get(name,0)+1
    def tensors(self):
        for name,accumulator in self.values.items():
            yield name,accumulator.tensors()

def velocity_diagnostics(snapshot):
    if snapshot is None:return []
    rows=[]
    for name,packed in snapshot.get('tracking',{}).items():
        target,actual=packed[:3],packed[3:6]
        stats=snapshot.get('tracking_stats',{}).get(name)
        minimum=stats[15:18].tolist() if stats is not None and len(stats)>=18 else list(MINIMUM_TARGET)
        rows.append({'command_name':name,'coordinate_frame':'body','axes':['x','y','yaw'],
            'units':['m/s','m/s','rad/s'],'target':clean(target.tolist()),'actual':clean(actual.tolist()),
            'error':clean((actual-target).tolist()),'absolute_error':clean(abs(actual-target).tolist()),
            'mae':clean(stats[:3].tolist()) if stats is not None else None,
            'rmse':clean(stats[3:6].tolist()) if stats is not None else None,
            'relative_error':relative_components(target.tolist(),actual.tolist(),minimum),
            'relative_mae':clean(stats[6:9].tolist()) if stats is not None and len(stats)>=18 else None,
            'relative_rmse':clean(stats[9:12].tolist()) if stats is not None and len(stats)>=18 else None,
            'relative_samples':[int(x) for x in stats[12:15]] if stats is not None and len(stats)>=18 else [0,0,0],
            'relative_min_target':minimum,
            'samples':snapshot.get('tracking_samples',{}).get(name,0)})
    return rows

def clean(value):
    if hasattr(value, 'detach'): value = value.detach().cpu().tolist()
    if isinstance(value, float): return value if math.isfinite(value) else None
    if isinstance(value, list): return [clean(x) for x in value]
    if isinstance(value, dict): return {str(k): clean(v) for k, v in value.items()}
    return value

def state_for_frame(environment, reward, action, terminal, snapshot=None):
    from workers.evaluation.corridor import corridor_state
    dt = environment.step_dt
    terms = []
    if reward is not None:
        manager=environment.reward_manager
        if hasattr(manager,'_step_reward'):
            entries=zip(manager.active_terms,manager._step_reward[0].detach().cpu().tolist())
        else:entries=((name,values[0]) for name,values in manager.get_active_iterable_terms(0))
        for name, value in entries:
            cfg = environment.reward_manager.get_term_cfg(name)
            terms.append({'name': name, 'weight': float(cfg.weight), 'weighted_rate': clean(float(value)),
                          'step_contribution': clean(float(value) * (dt if environment.cfg.scale_rewards_by_dt else 1))})
    return {'source': 'live-evaluation', 'reward': clean(reward), 'action': clean(action), 'terminal': terminal,
            'qpos': snapshot['data']['qpos'].tolist() if snapshot else clean(environment.sim.data.qpos[0]), 'qvel': snapshot['data']['qvel'].tolist() if snapshot else clean(environment.sim.data.qvel[0]),
            'ctrl': snapshot['data']['ctrl'].tolist() if snapshot else clean(environment.sim.data.ctrl[0]), 'reward_terms': terms,
            'velocity_tracking':velocity_diagnostics(snapshot),
            'translation_corridor':corridor_state(snapshot),
            'contact_count': None, 'contact_notice': '首版未采集 Warp 接触明细；不使用渲染副本的接触计算替代。'}
