"""Exercise actual task command terms on CPU tensors. No environment/physics/GL."""
import argparse,copy,json,sys,math
from pathlib import Path
from types import SimpleNamespace as NS
p=argparse.ArgumentParser();p.add_argument('--output-dir',required=True);a=p.parse_args();root=Path(__file__).resolve().parents[1];out=Path(a.output_dir).resolve()
if out==root or root in out.parents:p.error('输出必须在工作区外')
out.mkdir(parents=True,exist_ok=True);sys.path.insert(0,str(root))
import torch,mjlab.tasks,mjlab_microduck
from mjlab.tasks.registry import load_env_cfg
from mjlab.managers.command_manager import CommandManager
from workers.evaluation.commands import CommandController
class Scene(dict):pass
results=[]
for task in ('Mjlab-SitStand-Flat-MicroDuck','Mjlab-Velocity-Flat-MicroDuck'):
 cfg=load_env_cfg(task,play=True)
 data=NS(root_link_pos_w=torch.tensor([[0.,0.,.115]]),root_link_lin_vel_b=torch.zeros(1,3),root_link_ang_vel_b=torch.zeros(1,3),heading_w=torch.zeros(1),root_link_quat_w=torch.tensor([[1.,0.,0.,0.]]))
 scene=Scene(robot=NS(data=data));scene.terrain=NS(env_origins=torch.zeros(1,3))
 env=NS(num_envs=1,device='cpu',scene=scene,step_dt=cfg.sim.mujoco.timestep*cfg.decimation,episode_length_buf=torch.tensor([5]))
 env.command_manager=CommandManager(cfg.commands,env)
 configs={};dims={};names={}
 for group in ('actor','critic'):
  configs[group]={'sensor':NS(params={},func=lambda e:None)};dims[group]=[(2,)];names[group]=['sensor']
  for name,c in cfg.observations[group].terms.items():
   if c and c.func.__name__=='generated_commands':
    term=copy.deepcopy(c)
    if isinstance(term.scale,(tuple,list)):term.scale=torch.tensor(term.scale)
    configs[group][name]=term;names[group].append(name);dims[group].append(tuple(term.func(env,**term.params).shape[1:]))
 env.observation_manager=NS(active_terms=names,group_obs_term_dim=dims,group_obs_concatenate={'actor':True,'critic':True},get_term_cfg=lambda g,n:configs[g][n])
 controller=CommandController(env);descriptors=controller.descriptors();supported=[d for d in descriptors if d['supported']]
 assert supported
 observations={g:torch.full((1,sum(math.prod(d) for d in dims[g])),7.) for g in names}
 for entry in supported:
  values=[1] if entry['kind']=='posture' else [(f['range'][0]+f['range'][1])/2 for f in entry['fields']]
  if entry['kind']=='velocity':values[0]=min(entry['fields'][0]['range'][1],.1)
  controller.set(entry['name'],values,command_id='cpu-'+entry['name'])
 rng=torch.random.get_rng_state().clone();controller.patch_observations(observations)
 assert torch.equal(rng,torch.random.get_rng_state())
 assert all(torch.equal(v[:,:2],torch.tensor([[7.,7.]])) for v in observations.values())
 before={name:env.command_manager.get_term(name).command_counter.clone() for name in env.command_manager.active_terms}
 controller.manager.compute(env.step_dt)
 for entry in supported:
  actual=next(s for s in controller.state() if s['name']==entry['name'])
  assert actual['held'] and actual['applied_command_id']=='cpu-'+entry['name']
  expected=actual['requested']+[0,0] if entry['kind']=='posture' else actual['requested']
  assert torch.allclose(torch.tensor(actual['values'],dtype=torch.float32),torch.tensor(expected,dtype=torch.float32),atol=1e-6)
  assert torch.equal(before[entry['name']],env.command_manager.get_term(entry['name']).command_counter)
 posture=next((d for d in supported if d['kind']=='posture'),None)
 if posture:
  term=env.command_manager.get_term(posture['name']);assert 0<float(term.alpha[0])<1
 for entry in supported:
  controller.set(entry['name'],None,'release',command_id='release-'+entry['name'])
 assert all(not s['held'] for s in controller.state())
 # Real velocity term + CPU kinematics: signed errors and all-control-step statistics.
 velocity=next((d for d in descriptors if d['kind']=='velocity'),None)
 if velocity:
  from workers.evaluation.diagnostics import VelocityErrorStatistics,velocity_diagnostics
  import numpy as np
  term=env.command_manager.get_term(velocity['name'])
  term.command[0].copy_(torch.tensor([.1,.1,-.2]))
  data.root_link_lin_vel_b[0].copy_(torch.tensor([.2,-.3,0.]))
  data.root_link_ang_vel_b[0].copy_(torch.tensor([0.,0.,.4]))
  stats=VelocityErrorStatistics();stats.update(env)
  data.root_link_lin_vel_b[0].copy_(torch.tensor([-.1,.1,0.]))
  data.root_link_ang_vel_b[0].zero_();stats.update(env)
  packed=np.concatenate((term.command[0].numpy(),np.array([-.1,.1,0.])))
  rows=velocity_diagnostics({'tracking':{velocity['name']:packed},'tracking_stats':{n:t.numpy() for n,t in stats.tensors()},'tracking_samples':dict(stats.counts)})
  row=rows[0]
  assert np.allclose(row['error'],[-.2,0.,.2],atol=1e-6)
  assert np.allclose(row['mae'],[.15,.2,.4],atol=1e-6)
  assert np.allclose(row['rmse'],np.sqrt([.025,.08,.2]),atol=1e-6)
  assert row['samples']==2 and row['coordinate_frame']=='body'
  # Re-reading/camera frames do not count; no new control step was applied.
  list(stats.tensors());assert stats.counts[velocity['name']]==2
  stats.reset();assert stats.counts=={} and stats.values=={}
 # Resume native sampling for the posture/pose terms, without any physics step.
 if posture:
  controller.manager.compute(env.step_dt)
  for entry in supported:assert int(env.command_manager.get_term(entry['name']).command_counter[0])==int(before[entry['name']][0])+1
 results.append({'task_id':task,'descriptors':descriptors,'checks':['actual_command_classes','registered_ranges','manual_hold_no_resample','native_posture_ramp','command_observation_patch_preserves_sensor_and_rng','release_native_sampling','per_command_confirmation']+(['three_axis_body_velocity_error','control_step_mae_rmse','statistics_reset'] if velocity else [])})
# Snapshot packing is exercised with CPU tensors, without a MuJoCo model or GL.
import numpy as np
from workers.evaluation.rendering import capture_snapshot
cpu_data={name:torch.tensor(value,dtype=torch.float32) for name,value in {
 'qpos':[[1.,2.]],'qvel':[[3.]],'act':[[]],'ctrl':[[4.]],'mocap_pos':[[]],'mocap_quat':[[]],
 'xfrc_applied':[[[0.,0.,0.,0.,0.,0.]]],'qfrc_applied':[[0.]],'xpos':[[[5.,6.,7.]]],'time':[.02]}.items()}
source=NS(sim=NS(expanded_fields={'body_mass'},mj_model=NS(body_mass=np.array([1.,2.])),model=NS(body_mass=torch.tensor([[1.,2.]])),data=NS(**cpu_data)))
source.command_manager=env.command_manager
stats.update(env)
snapshot=capture_snapshot(source,stats)
tracking=snapshot['tracking'][velocity['name']].copy()
term.command.zero_();data.root_link_lin_vel_b.zero_()
assert np.allclose(snapshot['tracking'][velocity['name']],tracking)
assert not snapshot['tracking'][velocity['name']].flags.writeable
row=velocity_diagnostics(snapshot)[0]
assert row['samples']==1 and np.allclose(row['target'],[.1,.1,-.2],atol=1e-6)
assert np.allclose(row['actual'],[-.1,.1,0.],atol=1e-6)
source.sim.data.qpos[:]=0;source.sim.model.body_mass[:]=0
assert snapshot['data']['qpos'].tolist()==[1.,2.] and snapshot['model']['body_mass'].tolist()==[1.,2.]
assert snapshot['data']['xfrc_applied'].shape==(1,6)
assert not snapshot['data']['qpos'].flags.writeable
assert abs(float(snapshot['data']['time'])-.02)<1e-6
(out/'command-cpu-result.json').write_text(json.dumps({'passed':True,'source':'actual task command classes on CPU tensors; no physics','results':results,'snapshot_checks':['packed_field_alignment','immutable_snapshot_independent_of_live_tensors','same_packed_snapshot_command_actual_velocity_statistics']},ensure_ascii=False,indent=2))
print('Actual SitStand/Velocity command terms, hold/release, ramp, observation isolation passed on CPU')
