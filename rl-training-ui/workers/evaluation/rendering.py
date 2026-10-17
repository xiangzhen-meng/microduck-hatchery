"""Immutable CPU snapshots feed an independent native renderer. It never steps physics."""
import copy
import io
import math
import time
import mujoco
import numpy as np
from PIL import Image

def capture_snapshot(environment,velocity_statistics=None):
    import torch
    sim=environment.sim;items=[]
    for field in sorted(sim.expanded_fields):
        destination=getattr(sim.mj_model,field,None)
        if not isinstance(destination,np.ndarray) or not destination.size:continue
        tensor=getattr(sim.model,field)[0].detach()
        if tensor.numel()!=destination.size:raise RuntimeError('随机化字段形状不一致：'+field)
        items.append(('model',field,tensor))
    for field in ('qpos','qvel','act','ctrl','mocap_pos','mocap_quat','xfrc_applied','qfrc_applied','xpos','time'):
        tensor=getattr(sim.data,field)[0].detach()
        if tensor.numel():items.append(('data',field,tensor))
    from workers.evaluation.diagnostics import velocity_terms,velocity_actual
    for name,term in velocity_terms(environment):
        items.append(('tracking',name,torch.cat((term.command[0].detach(),velocity_actual(term)))))
    if velocity_statistics:
        for name,tensor in velocity_statistics.tensors():items.append(('tracking_stats',name,tensor))
    corridor=getattr(environment,'_translation_corridor_term',None)
    corridor_cfg=None
    if corridor is not None:
        corridor_cfg=environment.reward_manager.get_term_cfg('pure_translation_corridor')
        for field in ('active','origin','direction_w','command_counter'):
            items.append(('corridor',field,getattr(corridor,field)[0].detach()))
        items.append(('corridor','cost',corridor.output[0].detach()))
        items.append(('corridor','position',environment.scene['robot'].data.root_link_pos_w[0].detach()))
        command=environment.command_manager.get_term(corridor_cfg.params.get('command_name','twist'))
        items.append(('corridor','current_command_counter',command.command_counter[0].detach()))
        origins=getattr(environment.scene,'env_origins',None)
        if origins is not None:items.append(('corridor','ground_z',origins[0,2].detach()))
    # One GPU→CPU copy instead of one synchronized transfer per model/data field.
    packed=torch.cat([t.reshape(-1).to(torch.float64) for _,_,t in items]).cpu().numpy()
    packed.setflags(write=False)
    result={'model':{},'data':{}};offset=0
    for section,field,tensor in items:
        length=tensor.numel();result.setdefault(section,{})[field]=packed[offset:offset+length].reshape(tuple(tensor.shape));offset+=length
    result['tracking_samples']=dict(velocity_statistics.counts) if velocity_statistics else {}
    if corridor_cfg is not None:
        result['corridor'].update(half_width_m=corridor_cfg.params['half_width_m'],weight=corridor_cfg.weight)
    return result

class NativeRenderer:
    def __init__(self,environment,profile,static_model=None):
        self.env=environment;self.profile=profile
        self.model=copy.copy(environment.sim.mj_model if environment is not None else static_model)
        self.data=mujoco.MjData(self.model);self.model.vis.global_.offwidth=profile['width'];self.model.vis.global_.offheight=profile['height']
        self.renderer=mujoco.Renderer(self.model,height=profile['height'],width=profile['width'])
        self.camera=mujoco.MjvCamera();mujoco.mjv_defaultFreeCamera(self.model,self.camera)
        from types import SimpleNamespace
        cfg=environment.cfg.viewer if environment is not None else SimpleNamespace(distance=max(.4,float(self.model.stat.extent)*2.5),azimuth=120,elevation=-20)
        self.camera.distance=max(.1,cfg.distance);self.camera.azimuth,self.camera.elevation=cfg.azimuth,cfg.elevation;self.camera.type=mujoco.mjtCamera.mjCAMERA_FREE
        self.follow=True;self.offset=np.zeros(3)
        roots=[int(self.model.jnt_bodyid[i]) for i in range(self.model.njnt) if self.model.jnt_type[i]==mujoco.mjtJoint.mjJNT_FREE]
        self.track_body=roots[0] if roots else 0;self.default=(self.camera.distance,self.camera.azimuth,self.camera.elevation)
        self.opt=mujoco.MjvOption();self.opt.geomgroup[:]=cfg.geomgroup if hasattr(cfg,'geomgroup') else self.opt.geomgroup
        self.snapshot=None;self.pose_error=0;self.timings={}
        if environment is None:
            if self.model.nkey:mujoco.mj_resetDataKeyframe(self.model,self.data,0)
            mujoco.mj_forward(self.model,self.data)
    def camera_control(self,command):
        mode,dx,dy=command['mode'],command.get('dx',0),command.get('dy',0)
        if mode=='orbit':self.camera.azimuth-=dx*.3;self.camera.elevation=float(np.clip(self.camera.elevation-dy*.3,-89,89))
        elif mode=='zoom':self.camera.distance=float(np.clip(self.camera.distance*math.exp(dy*.002),.05,50))
        elif mode=='pan':
            angle=math.radians(self.camera.azimuth);d=np.array([math.sin(angle)*dx,-math.cos(angle)*dx,dy])*self.camera.distance*.0015
            if self.follow:self.offset+=d
            else:self.camera.lookat[:]+=d
        elif mode=='reset':self.camera.distance,self.camera.azimuth,self.camera.elevation=self.default;self.offset[:]=0;self.follow=True
        elif mode=='follow':self.follow=not self.follow
    def image(self,snapshot=None):
        started=time.perf_counter()
        if snapshot is not None and snapshot is not self.snapshot:
            self.snapshot=snapshot
            for field,value in snapshot['model'].items():destination=getattr(self.model,field);destination[:]=value.reshape(destination.shape)
            for field,value in snapshot['data'].items():
                if field in ('xpos','time'):continue
                destination=getattr(self.data,field);destination[:]=value.reshape(destination.shape)
            self.data.time=float(snapshot['data']['time'])
            mujoco.mj_forward(self.model,self.data)
            self.pose_error=float(np.max(np.abs(self.data.xpos-snapshot['data']['xpos'])))
            if self.pose_error>1e-4:raise RuntimeError('渲染模型位姿与物理快照不一致：'+str(self.pose_error))
        if self.follow:self.camera.lookat[:]=self.data.xpos[self.track_body]+self.offset
        self.renderer.update_scene(self.data,camera=self.camera,scene_option=self.opt)
        from workers.evaluation.corridor import corridor_state,draw_corridor
        draw_corridor(self.renderer.scene,corridor_state(snapshot),self.camera.lookat)
        pixels=self.renderer.render()
        rendered=time.perf_counter();stream=io.BytesIO()
        if self.profile.get('image_format','jpeg')=='png':Image.fromarray(pixels).save(stream,format='PNG',compress_level=1)
        else:Image.fromarray(pixels).save(stream,format='JPEG',quality=self.profile.get('jpeg_quality',82),subsampling=0)
        self.timings={'render_ms':(rendered-started)*1000,'encode_ms':(time.perf_counter()-rendered)*1000}
        return stream.getvalue()
    def close(self):self.renderer.close()
