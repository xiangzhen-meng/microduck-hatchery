"""Authoritative task physics; independent immutable snapshots feed native rendering."""
import hashlib,json,os,queue,signal,struct,sys,threading,time,traceback
from collections import deque
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
request=Path(sys.argv[1]).resolve();spec=json.loads(request.read_text());directory=request.parent;os.chdir(directory)
channel=os.fdopen(int(os.environ['RL_UI_CHANNEL_FD']),'wb',buffering=0);write_lock=threading.Lock()
commands=queue.Queue(maxsize=256);stopping=threading.Event()
def send(message,payload=b''):
 raw=json.dumps(dict(message,payload_size=len(payload)),ensure_ascii=False,allow_nan=False).encode()
 with write_lock:channel.write(struct.pack('!I',len(raw))+raw+payload)
def status(value,message='',**extra):send(dict(kind='status',status=value,message=message,**extra))
def inputs():
 for line in sys.stdin:
  try:
   if len(line)<=65536:commands.put(json.loads(line),timeout=1)
  except (ValueError,queue.Full):continue
 stopping.set()
signal.signal(signal.SIGTERM,lambda *_:stopping.set());threading.Thread(target=inputs,daemon=True).start()
environment=pipeline=None
try:
 status('starting','正在导入所选工作区的任务…')
 from adapters.source_revision import source_revision
 from adapters.model_revision import model_revision
 if source_revision(spec['repo_path'])!=spec['source_revision']:raise RuntimeError('任务源码在启动前发生变化，请重新选择任务和模型')
 if model_revision(spec['repo_path'])!=spec['model']['source_revision']:raise RuntimeError('模型资源发生变化，请重新读取模型')
 import torch,warp as wp,mjlab.tasks,mjlab_microduck,mujoco
 wp.config.kernel_cache_dir=os.environ['WARP_CACHE_PATH']
 from workers.evaluation.environment import create_environment
 from workers.evaluation.policy import load_policy
 from workers.evaluation.rendering import capture_snapshot
 from workers.evaluation.pipeline import RenderPipeline
 from workers.evaluation.commands import CommandController
 from workers.evaluation.disturbances import DisturbanceController
 from workers.evaluation.task_resets import TaskResetController
 from workers.evaluation.diagnostics import state_for_frame,VelocityErrorStatistics
 from workers.evaluation.run_limits import stop_reason
 if not torch.cuda.is_available():raise RuntimeError('测试需要 CUDA/MuJoCo-Warp，未替换物理引擎')
 status('starting','正在创建单环境并严格加载策略与归一化状态…')
 environment=create_environment(spec);wrapped,policy,policy_info=load_policy(environment,spec,directory)
 command_controller=CommandController(environment);disturbance_controller=DisturbanceController(environment,spec['seed']);velocity_statistics=VelocityErrorStatistics();pipeline=RenderPipeline(environment,spec['profile'],send)
 task_resets=TaskResetController(environment,spec['task_id'])
 if not pipeline.ready.wait(30):raise RuntimeError('原生渲染初始化超时')
 if pipeline.error:raise pipeline.error
 mujoco.mj_saveModel(environment.sim.mj_model,str(directory/'model.mjb'))
 protocol={'physics_dt':environment.physics_dt,'control_dt':environment.step_dt,'decimation':environment.cfg.decimation,
           'model_sha256':hashlib.sha256((directory/'model.mjb').read_bytes()).hexdigest(),'mujoco_version':mujoco.__version__,
           'policy_config':policy_info,'environment_source':spec['profile']['environment_source'],'num_envs':1,
           'selected_model':spec['model'],'gravity':environment.sim.mj_model.opt.gravity.tolist(),'commands':command_controller.descriptors(),
           'disturbances':disturbance_controller.descriptors(),'other_events':disturbance_controller.other_events,
           'task_resets':task_resets.descriptor,
           'ignored_episode_timeouts':environment._ui_ignored_episode_timeouts,
           'fixed_pose_targets':[{'name':name,'values':[0.]*len(environment.cfg.commands[name].ranges)} for name in ('head_pose','body_pose') if name in environment.cfg.commands and all(r==(0.,0.) for r in environment.cfg.commands[name].ranges)],
           'display_fps':spec['profile']['display_fps'],'transport':'binary-frame-stream','image_format':spec['profile'].get('image_format','jpeg')}
 generation,episode,control_step=1,1,0;running=terminal=False;advance=0;reward=action=None
 next_step=time.monotonic();next_capture=0;frame_dirty=True;last_command_id=None;last_step_ms=0;step_samples=deque(maxlen=60)
 status('paused','策略已加载，初始暂停；可下发任务 command。',generation=generation,protocol=protocol)
 with torch.inference_mode():
  observations=wrapped.get_observations()
  while not stopping.is_set():
   if pipeline.error:raise pipeline.error
   for _ in range(64):
    try:command=commands.get_nowait()
    except queue.Empty:break
    if command.get('generation')!=generation:continue
    kind=command['action']
    if kind=='camera':pipeline.camera_control(command)
    elif kind=='pause':running=False;status('paused','物理步进已暂停。')
    elif kind=='resume' and not terminal:running=True;next_step=time.monotonic();step_samples.clear();status('running','策略测试运行中。')
    elif kind=='step' and not terminal:running=False;advance+=1
    elif kind=='task_command':
     try:
      command_controller.set(command['name'],command.get('values'),command.get('mode','hold'),command['command_id'])
      observations=command_controller.patch_observations(observations);last_command_id=command['command_id'];frame_dirty=True
      status('running' if running else 'paused','任务 command 已应用。',last_command_id=last_command_id)
     except ValueError as exc:status('running' if running else 'paused',str(exc),last_command_error=command['command_id'])
    elif kind=='disturbance':
     try:
      disturbance_controller.set(command);frame_dirty=True
      status('running' if running else 'paused','干扰设置已应用。' if command['mode']=='configure' else '单次干扰已排队，将在下一个控制步施加。')
     except ValueError as exc:status('running' if running else 'paused',str(exc),last_command_error=command['command_id'])
    elif kind in ('reset','task_reset'):
     if kind=='task_reset':
      from contracts.task_resets import validate_task_reset
      try:validate_task_reset(command,task_resets.descriptor)
      except ValueError as exc:
       status('running' if running else 'paused',str(exc),last_command_error=command['command_id']);continue
     running=terminal=False;advance=0;environment.common_step_counter=0;task_resets.reset(spec['seed'],command.get('pose_id') if kind=='task_reset' else None,command['command_id']);command_controller.apply();policy.reset()
     observations=command_controller.patch_observations(wrapped.get_observations());generation+=1;episode+=1;control_step=0;reward=action=None
     velocity_statistics.reset()
     disturbance_controller.reset(spec['seed'])
     next_capture=0;frame_dirty=True;step_samples.clear()
     last_command_id=command['command_id']
     label=task_resets.state()['label'] if task_resets.descriptor else '任务原生起点'
     status('paused',f'已重置为{label}；保持手动 command 和干扰设置，点击运行继续。',generation=generation)
   now=time.monotonic()
   if not terminal and ((running and now>=next_step) or advance):
    begun=time.perf_counter();command_controller.apply();observations=command_controller.patch_observations(observations);action=policy(observations)
    if not torch.isfinite(action).all():raise RuntimeError('策略输出非有限数值')
    observations,reward_tensor,done,_=wrapped.step(action);reward=float(reward_tensor[0].item());control_step+=1;advance=max(0,advance-1)
    velocity_statistics.update(environment)
    last_step_ms=(time.perf_counter()-begun)*1000;step_samples.append((time.monotonic(),control_step));frame_dirty=True
    # Deadline belongs to the start of a control interval, not end-of-computation+dt.
    next_step+=environment.step_dt
    reason=stop_reason(bool(done[0].item()),control_step,environment.step_dt,spec.get('sim_seconds'))
    terminal=reason is not None
    if terminal:running=False;advance=0;status('paused','环境终止，保留终止状态。' if reason=='environment' else '已达到设置的观察时长；可重置或停止。')
    elif not running:status('paused','已完成一个策略控制步。')
   if frame_dirty and time.monotonic()>=next_capture:
    captured=time.perf_counter();snapshot=capture_snapshot(environment,velocity_statistics)
    diagnostics=state_for_frame(environment,reward,action[0] if action is not None else None,terminal,snapshot)
    diagnostics['commands']=command_controller.state()
    diagnostics['disturbances']=disturbance_controller.state()
    diagnostics['initial_pose']=task_resets.state()
    rate=(step_samples[-1][1]-step_samples[0][1])*environment.step_dt/(step_samples[-1][0]-step_samples[0][0]) if len(step_samples)>1 else None
    metadata={'session_id':spec['session_id'],'generation':generation,'episode':episode,'control_step':control_step,
              'sim_time':float(snapshot['data']['time']),'diagnostics':diagnostics,'last_command_id':last_command_id,
              'telemetry':{'snapshot_ms':(time.perf_counter()-captured)*1000,'policy_step_ms':last_step_ms,'realtime_factor':rate,'target_display_fps':spec['profile']['display_fps']}}
    pipeline.offer(snapshot,metadata);frame_dirty=False;next_capture=time.monotonic()+1/spec['profile']['display_fps']
   if not running or time.monotonic()<next_step:stopping.wait(.001)
 status('stopped','正在释放渲染器与环境。')
except Exception as exc:
 traceback.print_exc(file=sys.stderr);status('failed',str(exc))
finally:
 if pipeline:pipeline.close()
 if environment:environment.close()
 channel.close()
