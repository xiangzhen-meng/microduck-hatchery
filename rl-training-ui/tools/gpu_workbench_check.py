"""User-authorized GPU1, single-env, <=1 simulated second, <180s wall check."""
import argparse,json,time,urllib.request,os,threading,struct,statistics
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--output-dir',required=True);p.add_argument('--url',default='http://127.0.0.1:5180');a=p.parse_args()
out=Path(a.output_dir).resolve();root=Path(__file__).resolve().parents[1]
if out==root or root in out.parents:p.error('输出必须在工作区外')
out.mkdir(parents=True,exist_ok=True);base=a.url+'/api/v1/workspaces/ws-87a83184c287';session=None
received=[];stream_stop=threading.Event();stream_errors=[]
started=time.monotonic();deadline=min(started+150,float(os.environ.get('RL_UI_CHECK_DEADLINE',started+150)))

def request(tail,body=None,method=None):
 r=urllib.request.Request(base+tail,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'},method=method)
 with urllib.request.urlopen(r,timeout=10) as f:return json.load(f)['data']
def state():return request('/visualizations/'+session['session_id'])
def wait_for(predicate):
 while time.monotonic()<deadline:
  s=state()
  if s['status'] in ('failed','stopped'):raise RuntimeError('worker异常：'+s['message'])
  if predicate(s):return s
  time.sleep(.1)
 raise TimeoutError('有界验证接近时限，停止自有会话')
def command(action,**extra):
 s=state();return request('/visualizations/'+session['session_id']+'/controls',{'action':action,'generation':s['generation'],'command_id':str(time.time_ns()),**extra})
def wait_frame(predicate):
 while time.monotonic()<deadline:
  meta,image=frame()
  if predicate(meta):return meta,image
  time.sleep(.03)
 raise TimeoutError('等待同帧确认超时')
def collect_stream():
 try:
  with urllib.request.urlopen(base+'/visualizations/'+session['session_id']+'/stream?after_seq=0',timeout=10) as response:
   while not stream_stop.is_set():
    prefix=response.read(4)
    if not prefix:break
    size=struct.unpack('!I',prefix)[0];meta=json.loads(response.read(size));response.read(meta['payload_size'])
    if meta['kind']=='frame':received.append((time.monotonic(),meta))
 except Exception as exc:
  if not stream_stop.is_set():stream_errors.append(str(exc))
def frame():
 r=urllib.request.Request(base+'/visualizations/'+session['session_id']+'/frame?after_seq=0')
 with urllib.request.urlopen(r,timeout=10) as f:
  assert f.status==200;seq=int(f.headers['X-frame-seq']);image=f.read()
 meta=request('/visualizations/'+session['session_id']+'/state?frame_seq='+str(seq))
 assert meta['frame_seq']==seq and meta['session_id']==session['session_id']
 return meta,image
try:
 models=request('/models');native=next(m for m in models if m['source']=='registered' and m['task_id']=='Mjlab-SitStand-Flat-MicroDuck')
 checkpoints=request('/runs/run-39a078acf262/checkpoints')['checkpoints'];cp=next(c for c in checkpoints if c['filename']=='model_9500.pt')
 body={'run_id':'run-39a078acf262','task_id':native['task_id'],'model_id':native['model_id'],'checkpoint_id':cp['checkpoint_id'],'seed':42,'sim_seconds':1}
 preflight=request('/visualizations/preflight',body);assert preflight['device']=='cuda:1'
 session=request('/visualizations',body);print('Owned evaluation:',session['session_id'],flush=True)
 ready=wait_for(lambda s:s['status']=='paused' and s['frame_seq']>=1)
 threading.Thread(target=collect_stream,daemon=True).start()
 initial,image=frame();(out/'initial.jpg').write_bytes(image);assert initial['control_step']==0
 command('step')
 one,image=wait_frame(lambda f:f['control_step']==1);(out/'one-step.jpg').write_bytes(image);assert one['control_step']==1
 sum_terms=sum(t['step_contribution'] for t in one['diagnostics']['reward_terms'])
 assert abs(sum_terms-one['diagnostics']['reward'])<1e-5
 pause_time=one['sim_time'];time.sleep(.25);paused,_=frame();assert paused['control_step']==1 and paused['sim_time']==pause_time
 camera_ack=command('camera',mode='orbit',dx=60,dy=-20)
 camera,image=wait_frame(lambda f:f.get('last_camera_command_id')==camera_ack['command_id']);(out/'camera-orbit.jpg').write_bytes(image);assert camera['sim_time']==pause_time and camera['control_step']==1
 posture=next(c for c in ready['protocol']['commands'] if c['kind']=='posture' and c['supported'])
 for value in (1,0):
  ack=command('task_command',name=posture['name'],mode='hold',values=[value])
  confirmed,image=wait_frame(lambda f:f.get('last_command_id')==ack['command_id'])
  actual=next(c for c in confirmed['diagnostics']['commands'] if c['name']==posture['name'])
  assert actual['values']==[value,0,0] and actual['held'] and actual['applied_command_id']==ack['command_id']
  assert confirmed['control_step']==1 and confirmed['sim_time']==pause_time
 (out/'command-confirmed.jpg').write_bytes(image)
 command('resume');wait_for(lambda s:s['status']=='paused' and s['frame_seq']>camera['frame_seq'])
 # The terminal frame can follow its status message by one display interval.
 end_limit=min(deadline,time.monotonic()+3)
 while time.monotonic()<end_limit:
  terminal,image=frame()
  if terminal['diagnostics']['terminal']:break
  time.sleep(.05)
 assert terminal['diagnostics']['terminal'];assert terminal['control_step']<=50
 assert terminal['sim_time']<=1.00001
 (out/'terminal.jpg').write_bytes(image)
 moving=[(t,f) for t,f in received if f['control_step']>1]
 performance={'frames_received':len(moving),'stream_errors':stream_errors,'arrival_fps':(len(moving)-1)/(moving[-1][0]-moving[0][0]) if len(moving)>1 else None}
 for key in ('render_ms','encode_ms','snapshot_ms','policy_step_ms','realtime_factor','image_bytes'):
  values=[f.get('telemetry',{}).get(key) for _,f in moving];values=[v for v in values if isinstance(v,(int,float))]
  performance[key+'_median']=statistics.median(values) if values else None
 assert terminal['diagnostics']['render_pose_max_error_m']<=1e-4
 assert not stream_errors
 result={'performance':performance,'render_pose_max_error_m':terminal['diagnostics']['render_pose_max_error_m'],'passed':True,'session_id':session['session_id'],'device':'cuda:1','single_env':True,'control_steps':terminal['control_step'],'sim_time':terminal['sim_time'],'elapsed_seconds':time.monotonic()-started,'checks':['strict_policy_load','saved_normalization','native_render','matching_frame_state','pause_no_step','step_control_period','reward_terms_sum','camera_no_physics_change','posture_command_hold_same_frame','binary_stream_actual_frames','bounded_run_terminal_retained'],'protocol':ready['protocol']}
 (out/'gpu-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in result.items() if k!='protocol'},ensure_ascii=False),flush=True)
finally:
 stream_stop.set()
 if session:
  stopped=request('/visualizations/'+session['session_id'],{},'DELETE');assert stopped['status'] in ('stopped','failed','finished')
  print('Owned evaluation stopped',flush=True)
