"""Positive browser/IPC fixture. No MuJoCo environment, GPU, or real inference."""
import argparse,base64,hashlib,json,os,struct,sys,threading,time,urllib.request,zlib
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--session',required=True);p.add_argument('--output-dir',required=True);a=p.parse_args()
root=Path(__file__).resolve().parents[1];out=Path(a.output_dir).resolve()
if out==root or root in out.parents:p.error('输出必须在工作区外')
out.mkdir(parents=True,exist_ok=True);sys.path.insert(0,str(root))
from server.app import make_services
from server.routing import StudioServer
s=make_services('fixture',out/'state');manager=s['evaluation_manager'];manager.device='CPU interaction fixture'
def chunk(kind,data):return struct.pack('!I',len(data))+kind+data+struct.pack('!I',zlib.crc32(kind+data)&0xffffffff)
png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!IIBBBBB',1,1,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b'\0\x30\x50\x30'))+chunk(b'IEND',b'')
(out/'pixel.png').write_bytes(png);model=out/'compiled.mjb';model.write_bytes(b'CPU IPC fixture, not a MuJoCo model')
task='Mjlab-Velocity-Flat-MicroDuck';mid='native-cpu-fixture';cp={'checkpoint_id':'cp-fixture','filename':'fixture.pt','size_bytes':20,'ready':True}
detail={'model_id':mid,'name':'CPU interaction fixture','source':'registered','task_id':task,'parameter_source':'CPU interaction fixture','joints':[],'actuators':[],'actuator_groups':[],'mass_kg':None,'total_power_limit_w':None,'model_sha256':hashlib.sha256(model.read_bytes()).hexdigest(),'interface_sha256':'CPU fixture','compiled_path':str(model),'notice':'仅验证浏览器交互和 IPC。'}
s['models'].list=lambda wid:[detail];s['models'].details=lambda wid,key:detail
s['checkpoints'].list=lambda wid,rid:{'checkpoints':[cp],'notice':'CPU interaction fixture'}
fields=[{'key':key,'label':label,'unit':unit,'range':[-1,1]} for key,label,unit in [('lin_vel_x','前进速度','m/s'),('lin_vel_y','横移速度','m/s'),('ang_vel_z','转向角速度','rad/s')]]
commands=[{'name':'twist','kind':'velocity','class_name':'cpu.fixture.VelocityCommand','fields':fields,'supported':True}]
protocol={'physics_dt':.005,'control_dt':.02,'decimation':4,'policy_config':{'source':'CPU interaction fixture','registered_fallback_fields':[]},'commands':commands}
def prepare(wid,body):
 return {'kind':'policy','workspace_id':wid,'repo_path':str(out),'task_id':task,'model':detail,'checkpoint':cp,'seed':42,'sim_seconds':1,'profile':{'max_wall_seconds':60},'fixture_image':str(out/'pixel.png'),'fixture_protocol':protocol},None,None
s['visualizations'].prepare=prepare
worker=out/'ipc_fixture.py'
worker.write_text('''import json,os,struct,sys\nfrom pathlib import Path\ns=json.loads(Path(sys.argv[1]).read_text());channel=os.fdopen(int(os.environ['RL_UI_CHANNEL_FD']),'wb',buffering=0)\nseq=0;step=0;values=[0,0,0];held=False;last=None;camera=None\ndef send(meta,image=b''):\n raw=json.dumps(dict(meta,payload_size=len(image))).encode();channel.write(struct.pack('!I',len(raw))+raw+image)\ndef frame():\n global seq\n seq+=1;send({'kind':'frame','session_id':s['session_id'],'generation':1,'frame_seq':seq,'episode':1,'control_step':step,'sim_time':step*.02,'image_mime':'image/png','last_command_id':last,'last_camera_command_id':camera,'diagnostics':{'source':'CPU browser/IPC fixture, no physics','reward':None,'terminal':False,'reward_terms':[],'action':None,'qpos':[],'qvel':[],'ctrl':[],'commands':[{'name':'twist','values':values,'held':held,'applied_command_id':last}]}},Path(s['fixture_image']).read_bytes())\nsend({'kind':'status','status':'paused','message':'CPU browser/IPC fixture, no physics','generation':1,'protocol':s['fixture_protocol']});frame()\nfor line in sys.stdin:\n c=json.loads(line)\n if c['action']=='task_command':\n  held=c['mode']=='hold';values=c.get('values',[0,0,0]) if held else [0,0,0];last=c['command_id']\n elif c['action']=='camera':camera=c['command_id']\n elif c['action']=='step':step+=1\n frame()\n''')
manager.worker_command=lambda session,request:[sys.executable,'-u',str(worker),str(request)]
server=StudioServer(('127.0.0.1',0),s,root/'web');threading.Thread(target=server.serve_forever,daemon=True).start()
base='http://127.0.0.1:5181/session/'+a.session

def call(path,data=None):
 request=urllib.request.Request(base+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'})
 with urllib.request.urlopen(request,timeout=30) as response:return json.load(response)['value']
def js(script):return call('/execute/sync',{'script':script,'args':[]})
def click(selector):js('document.querySelector('+json.dumps(selector)+').click()')
def value(selector,text):js('const e=document.querySelector('+json.dumps(selector)+');e.value='+json.dumps(text)+';e.dispatchEvent(new Event("change",{bubbles:true}));')
def wait(script):
 end=time.monotonic()+15
 while time.monotonic()<end:
  if js(script):return
  time.sleep(.05)
 raise AssertionError(script)
try:
 call('/window/rect',{'width':1440,'height':1100});call('/url',{'url':f'http://127.0.0.1:{server.server_port}/'})
 wait("return !!document.querySelector('[data-nav=workbench]')")
 js("window.__commandErrors=[];window.addEventListener('error',e=>window.__commandErrors.push(e.message));window.addEventListener('unhandledrejection',e=>window.__commandErrors.push(String(e.reason)))")
 click('[data-nav=workbench]');wait("return document.querySelector('#wb-task')?.options.length>1")
 value('#wb-task',task);wait("return document.querySelector('#wb-run')?.options.length>1")
 value('#wb-run','run-0-current');wait("return document.querySelector('#wb-checkpoint')?.options.length===2 && !document.querySelector('[data-wb=start]').disabled")
 assert js("return document.querySelector('.workbench-setup').getBoundingClientRect().bottom<=document.querySelector('.workbench-stage').getBoundingClientRect().top && document.querySelector('.workbench-below').getBoundingClientRect().top>=document.querySelector('.workbench-stage').getBoundingClientRect().bottom")
 click('[data-wb=start]');wait("return document.querySelector('#wb-image')?.hidden===false && !!document.querySelector('[data-command-name=twist]')")
 assert js("return document.querySelector('#wb-image').tagName")=='CANVAS'
 assert js("return Array.from(document.querySelector('#wb-image').getContext('2d').getImageData(0,0,1,1).data)")==[48,80,48,255]
 assert js("return !document.querySelector('.command-details').open")
 for preset,target in [('forward','0.5 / 0 / 0'),('backward','-0.5 / 0 / 0'),('left','0 / 0.5 / 0'),('right','0 / -0.5 / 0'),('turn-left','0 / 0 / 0.5'),('turn-right','0 / 0 / -0.5')]:
  click('[data-command-preset='+preset+']')
  wait('return document.querySelector("[data-command-current]").textContent.endsWith('+json.dumps(target)+') && document.querySelector("[data-command-feedback]").textContent.includes("已应用")')
  assert js('return document.querySelector("[data-command-preset='+preset+']").getAttribute("aria-pressed")')=='true'
 assert js("return !document.querySelector('.command-details').open && document.querySelector('[data-command-preset=forward]').offsetHeight>0")
 js("document.querySelector('.workbench-command-panel').scrollIntoView({block:'center'})")
 (out/'commands-collapsed-cpu-fixture.png').write_bytes(base64.b64decode(call('/screenshot')))
 click('.command-details>summary');assert js("return document.querySelector('.command-details').open")
 before=js("return document.querySelector('[data-command-current]').textContent")
 value('[data-command-speed=lin_vel_x]','0.2')
 assert js("return document.querySelector('[data-command-current]').textContent")==before
 assert '0.2 m/s' in js("return document.querySelector('[data-command-preset=forward]').title")
 js("document.querySelector('.workbench-command-panel').scrollIntoView({block:'center'})")
 (out/'commands-expanded-cpu-fixture.png').write_bytes(base64.b64decode(call('/screenshot')))
 click('.command-details>summary');click('[data-command-preset=forward]')
 wait("return document.querySelector('[data-command-current]').textContent.endsWith('0.2 / 0 / 0') && document.querySelector('[data-command-feedback]').textContent.includes('已应用')")
 click('.command-details>summary')
 value('[data-command-speed=lin_vel_y]','')
 click('[data-command-action=zero]')
 wait("return document.querySelector('[data-command-current]').textContent.endsWith('0 / 0 / 0') && document.querySelector('[data-command-feedback]').textContent.includes('已应用')")
 click('[data-command-preset=forward]')
 wait("return document.querySelector('[data-command-current]').textContent.endsWith('0.2 / 0 / 0') && document.querySelector('[data-command-feedback]').textContent.includes('已应用')")
 value('[data-command-speed=lin_vel_y]','0.5')
 value('[data-command-field="0"]','0.25');click('[data-command-name=twist] [type=submit]')
 wait("return document.querySelector('[data-command-current]').textContent.includes('0.25') && document.querySelector('[data-command-feedback]').textContent.includes('已应用')")
 assert js("return document.querySelector('[data-command-mode]').textContent")=='手动保持'
 before=js("return document.querySelector('#wb-frame').textContent")
 js("document.querySelector('#wb-viewport').dispatchEvent(new WheelEvent('wheel',{deltaY:50,cancelable:true}))")
 wait('return document.querySelector("#wb-frame").textContent!=='+json.dumps(before))
 assert js("return document.querySelector('#wb-step').textContent")=='0'
 click('[data-command-action=release]');wait("return document.querySelector('[data-command-mode]').textContent==='任务采样' && document.querySelector('[data-command-feedback]').textContent.includes('已应用')")
 click('[data-command-live]')
 for v in ('0.1','0.2','0.4'):value('[data-command-field="0"]',v)
 wait("return document.querySelector('[data-command-current]').textContent.includes('0.4') && document.querySelector('[data-command-feedback]').textContent.includes('已应用')")
 click('[data-command-action=zero]');wait("return document.querySelector('[data-command-current]').textContent.includes('0 / 0 / 0')")
 click('[data-wb=step]');wait("return document.querySelector('#wb-step').textContent==='1'")
 js("document.querySelector('#wb-viewport').scrollIntoView({block:'center'})")
 (out/'commands-cpu-fixture.png').write_bytes(base64.b64decode(call('/screenshot')))
 click('[data-wb=stop]');wait("return document.querySelector('#wb-status').textContent==='尚未开始'")
 assert js('return window.__commandErrors')==[]
 result={'passed':True,'source':'CPU browser/IPC fixture, NOT physics or policy inference','checks':['selection_above_viewer','commands_below_viewer','collapsed_target_fields','six_direction_shortcuts','edit_shortcut_speed_without_sending','shortcut_same_frame_confirmation','valid_shortcut_and_stop_while_editing_other_speed','continuous_frame_decode_to_canvas','command_submit_and_same_frame_confirmation','release_task_sampling','live_latest_target','zero_target','camera_frame_without_control_step','step','stop','no_runtime_errors']}
 (out/'browser-command-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False))
finally:
 call('/url',{'url':'about:blank'});server.shutdown();server.server_close();manager.close()
