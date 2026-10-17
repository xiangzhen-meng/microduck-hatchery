"""CPU MuJoCo specification inspection shared by reader and test workers."""
import dataclasses
import hashlib
import json
import math
from pathlib import Path
import mujoco

def scalar(value):
    if dataclasses.is_dataclass(value): return {f.name: scalar(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, dict): return {str(k): scalar(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)): return [scalar(v) for v in value]
    if isinstance(value, float): return value if math.isfinite(value) else None
    if isinstance(value, (str, int, bool)) or value is None: return value
    return str(value)

def interface(model):
    names = lambda kind, n: [mujoco.mj_id2name(model, kind, i) or '' for i in range(n)]
    return {'nq': model.nq, 'nv': model.nv, 'joints': names(mujoco.mjtObj.mjOBJ_JOINT, model.njnt),
            'joint_types': model.jnt_type.tolist(), 'joint_bodies': model.jnt_bodyid.tolist(),
            'bodies': names(mujoco.mjtObj.mjOBJ_BODY, model.nbody), 'body_parents': model.body_parentid.tolist(),
            'sites': names(mujoco.mjtObj.mjOBJ_SITE, model.nsite),
            'geoms': names(mujoco.mjtObj.mjOBJ_GEOM, model.ngeom),
            'actuators': names(mujoco.mjtObj.mjOBJ_ACTUATOR, model.nu),
            'actuator_transmissions': model.actuator_trnid.tolist()}

def interface_hash(model):
    return hashlib.sha256(json.dumps(interface(model), sort_keys=True).encode()).hexdigest()

def robot_entity(cfg):
    candidates = [(name, entity) for name, entity in cfg.scene.entities.items() if entity.articulation is not None]
    if len(candidates) != 1:
        raise ValueError('首版模型替换要求任务中有且只有一个关节机体；当前任务不支持自动替换')
    return candidates[0]

def entity_model(cfg, xml=None):
    name, entity_cfg = robot_entity(cfg)
    if xml:
        original = entity_cfg.spec_fn().compile()
        replacement = mujoco.MjSpec.from_file(str(xml)).compile()
        if interface_hash(original) != interface_hash(replacement):
            raise ValueError('导入模型与测试任务的关节、机体、几何体、site 或执行器映射不兼容')
        entity_cfg.spec_fn = lambda: mujoco.MjSpec.from_file(str(xml))
    # Entity builds the same actuator/spec editors used by the task, without a sim.
    entity = entity_cfg.build()
    return name, entity, entity.spec.compile()

def driver_details(actuator, config):
    """Read the built actuator before sim initialization; no stepping or tensors."""
    result={'targets':list(actuator.target_names),'command_field':actuator.command_field,
            'kp':config.get('stiffness'),'kd':config.get('damping'),'gain_kind':'pd'}
    bam=getattr(actuator,'_bam_model',None)
    if bam is None:return result
    controller=bam.actuator
    parameters={key:scalar(value.value) for key,value in vars(bam).items() if hasattr(value,'value')}
    resolved=getattr(actuator.cfg,'_resolved_json_path',None)
    result.update(family='BAM',model=bam.name,motor=bam.actuator_name,
        controller_class=type(controller).__module__+'.'+type(controller).__name__,
        kp=scalar(controller.kp),kd=scalar(getattr(controller,'kd',None)),gain_kind='firmware',
        supply_voltage=scalar(controller.vin),error_gain=scalar(getattr(controller,'error_gain',None)),
        max_pwm=scalar(getattr(controller,'max_pwm',None)),max_current=scalar(getattr(controller,'max_current',None)),
        parameters=parameters,parameter_path=str(resolved) if resolved else None,
        parameter_sha256=hashlib.sha256(Path(resolved).read_bytes()).hexdigest() if resolved else None,
        gain_notice='K_P 来自已加载固件控制器，包含任务覆盖；未提供独立 K_D 时保持未配置。BAM 的 kd_scale 调整反电动势阻尼，不是固件 D 增益。显示注册配置与辨识参数，不是运行随机化后的值。')
    kt,resistance=parameters.get('kt'),parameters.get('R')
    if isinstance(kt,(int,float)) and isinstance(resistance,(int,float)) and resistance>0:
        result['electrical_damping']=kt**2/resistance
    return result

def describe(model, cfg=None, entity=None):
    groups=[]
    if entity is not None and entity.cfg.articulation:
        for index,actuator in enumerate(entity.cfg.articulation.actuators):
            data=scalar(actuator)
            groups.append({'class_name': type(actuator).__module__+'.'+type(actuator).__name__, 'config': data,
                           'delay_steps': [actuator.delay_min_lag, actuator.delay_max_lag],
                           'delay_ms': [actuator.delay_min_lag*cfg.sim.mujoco.timestep*1000, actuator.delay_max_lag*cfg.sim.mujoco.timestep*1000],
                           'power_limit_w': data.get('power_limit', data.get('max_power')),
                           'driver':driver_details(entity.actuators[index],data)})
    direct={}
    for a in range(model.nu):
        if int(model.actuator_trntype[a]) in (0,1): direct.setdefault(int(model.actuator_trnid[a,0]),[]).append(a)
    has_indirect=any(int(t) not in (0,1) for t in model.actuator_trntype)
    joints=[]
    for i in range(model.njnt):
        kind=int(model.jnt_type[i]); limited=bool(model.jnt_limited[i])
        joints.append({'name': mujoco.mj_id2name(model,mujoco.mjtObj.mjOBJ_JOINT,i) or f'joint-{i}',
                       'index':i,'body_name':mujoco.mj_id2name(model,mujoco.mjtObj.mjOBJ_BODY,int(model.jnt_bodyid[i])),
                       'actuator_ids':direct.get(i,[]),'actuation':'direct' if i in direct else 'unknown' if has_indirect else 'passive',
                       'type': {0:'free',1:'ball',2:'slide',3:'hinge'}[kind], 'limited':limited,
                       'position_range':model.jnt_range[i].tolist() if limited else None,
                       'unit':'m' if kind==2 else 'rad', 'velocity_limit':None, 'power_limit_w':None})
    actuators=[]
    for i in range(model.nu):
        actuators.append({'name':mujoco.mj_id2name(model,mujoco.mjtObj.mjOBJ_ACTUATOR,i) or f'actuator-{i}',
                          'force_range':model.actuator_forcerange[i].tolist() if model.actuator_forcelimited[i] else None,
                          'control_range':model.actuator_ctrlrange[i].tolist() if model.actuator_ctrllimited[i] else None,
                          'power_limit_w':None,'joint_name':mujoco.mj_id2name(model,mujoco.mjtObj.mjOBJ_JOINT,int(model.actuator_trnid[i,0])) if int(model.actuator_trntype[i]) in (0,1) else None})
    return {'source':'compiled-task-entity' if cfg else 'compiled-imported-mjcf', 'joints':joints, 'actuators':actuators,
            'actuator_groups':groups,'total_power_limit_w':None,'mass_kg':float(model.body_mass.sum()),
            'physics_dt':cfg.sim.mujoco.timestep if cfg else None, 'decimation':cfg.decimation if cfg else None,
            'interface_sha256':interface_hash(model),'dimensions':{'nq':model.nq,'nv':model.nv,'nu':model.nu,'nbody':model.nbody,'ngeom':model.ngeom},
            'notice':'位置与输出范围来自实际编译模型；任务执行器延迟来自注册 play 配置。模型未显式提供的速度、功率及总功率限制保持未知。'}
