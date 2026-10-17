"""Explicit adapters for task command terms. Never change observations or qpos generically."""
import math
from workers.command_types import command_kind

class CommandController:
 def __init__(self,environment):
  self.env=environment;self.manager=environment.command_manager;self.entries={};self.held={};self.applied={};self.observation_slots={}
  obs=environment.observation_manager
  for group,names in obs.active_terms.items():
   offset=0
   for name,shape in zip(names,obs.group_obs_term_dim[group]):
    cfg=obs.get_term_cfg(group,name);size=math.prod(shape);command_name=cfg.params.get('command_name')
    if command_name and cfg.func.__name__=='generated_commands':
     usable=not cfg.history_length and not cfg.delay_max_lag and cfg.noise is None
     self.observation_slots.setdefault(command_name,[]).append((group,name,offset,size,cfg,usable))
    offset+=size
  for name in self.manager.active_terms:
   term=self.manager.get_term(name);kind=command_kind(term)
   if kind=='velocity':
    fields=[{'key':k,'label':label,'unit':unit,'range':list(getattr(term.cfg.ranges,k))} for k,label,unit in [('lin_vel_x','前进速度','m/s'),('lin_vel_y','横移速度','m/s'),('ang_vel_z','转向角速度','rad/s')]]
   elif kind=='posture':fields=[{'key':'sit_flag','label':'姿态目标','unit':'','range':[0,1],'choices':[{'value':0,'label':'起身'},{'value':1,'label':'坐下'}]}]
   elif kind=='pose':
    labels=['颈俯仰','头俯仰','头偏航','头侧倾'] if name=='head_pose' and len(term.cfg.ranges)==4 else [f'位姿分量 {i+1}' for i in range(len(term.cfg.ranges))]
    fields=[{'key':str(i),'label':labels[i],'unit':'rad' if name=='head_pose' else '任务定义','range':list(r)} for i,r in enumerate(term.cfg.ranges)]
   else:fields=[]
   slots=self.observation_slots.get(name,[])
   supported=bool(kind and slots and all(s[-1] for s in slots))
   self.entries[name]={'name':name,'kind':kind or 'unsupported','class_name':type(term).__module__+'.'+type(term).__name__,'fields':fields,'supported':supported,'fixed':kind=='pose' and name in ('head_pose','body_pose') and all(f['range']==[0.,0.] for f in fields),'notice':'' if supported else '此命令类型或观测历史未接入手动控制，保持任务原生行为。'}
  original=self.manager.compute
  def compute(dt):self.apply();original(dt);self.apply()
  self.manager.compute=compute
 def descriptors(self):return list(self.entries.values())
 def set(self,name,values,mode='hold',command_id=None):
  entry=self.entries.get(name)
  if not entry or not entry['supported']:raise ValueError('任务命令不支持手动控制')
  term=self.manager.get_term(name)
  if mode=='release':
   self.held.pop(name,None);self.applied[name]=command_id;term.time_left[:]=0;return
  if mode!='hold' or not isinstance(values,list) or len(values)!=len(entry['fields']):raise ValueError('命令维度不匹配')
  for value,field in zip(values,entry['fields']):
   if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value) or not field['range'][0]<=value<=field['range'][1]:raise ValueError('命令超出注册任务范围')
   if field.get('choices') and value not in [c['value'] for c in field['choices']]:raise ValueError('姿态目标必须为站立或坐下')
  # Held Web commands bypass native resampling. Advance identity once for a
  # new manual velocity command, only in tasks with an actual corridor term.
  corridor=getattr(self.env,'_translation_corridor_term',None)
  if corridor is not None and entry['kind']=='velocity':
   cfg=self.env.reward_manager.get_term_cfg('pure_translation_corridor')
   if cfg.params.get('command_name','twist')==name:term.command_counter[0]+=1
  self.held[name]=list(values);self.applied[name]=command_id;self.apply()
 def apply(self):
  for name,values in self.held.items():
   term=self.manager.get_term(name);term.time_left[:]=1e9
   if self.entries[name]['kind']=='velocity':
    for flag in ('is_standing_env','is_heading_env','is_world_env','is_forward_env'):getattr(term,flag)[:]=False
   row=values+[0,0] if self.entries[name]['kind']=='posture' else values
   term.command[0].copy_(term.command.new_tensor(row))
   if self.entries[name]['kind']=='velocity':term.vel_command_w[0].copy_(term.command[0])
 def patch_observations(self,observations):
  # Patch only direct command terms. Preserve sensor noise and delay/history state.
  for name in self.held:
   for group,term_name,offset,size,cfg,_ in self.observation_slots[name]:
    value=cfg.func(self.env,**cfg.params).clone()
    if cfg.clip:value.clamp_(*cfg.clip)
    if cfg.scale is not None:value.mul_(cfg.scale)
    if self.env.observation_manager.group_obs_concatenate[group]:observations[group][:,offset:offset+size].copy_(value.reshape(self.env.num_envs,size))
    else:observations[group][term_name].copy_(value)
  return observations
 def state(self):
  return [{'name':name,'kind':entry['kind'],'fixed':entry['fixed'],'held':name in self.held,'requested':self.held.get(name),'applied_command_id':self.applied.get(name),'values':self.manager.get_command(name)[0].detach().cpu().tolist()} for name,entry in self.entries.items()]
