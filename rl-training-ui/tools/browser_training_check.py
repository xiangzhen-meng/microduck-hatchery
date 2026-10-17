"""Positive HTTP/browser/queue validation using CPU fixtures, never MuJoCo."""
import argparse,base64,copy,json,os,sys,threading,time,urllib.request
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--session',required=True);p.add_argument('--output-dir',required=True);a=p.parse_args()
root=Path(__file__).resolve().parents[1];out=Path(a.output_dir).resolve()
if out==root or root in out.parents:p.error('输出必须位于工作区外')
out.mkdir(parents=True,exist_ok=True);sys.path.insert(0,str(root))
from server.app import make_services
from server.routing import StudioServer
from integration.run_manifest import begin_run
from adapters.run_config import read_config
s=make_services('fixture',out/'state',training_enabled=True)
repo=out/'workspace';(repo/'src/mjlab_microduck').mkdir(parents=True,exist_ok=True)
w=s['workspaces'].add({'name':'CPU 页面验证工作区','repo_path':str(repo)})
cfg=copy.deepcopy(s['catalog'].fixture[0]);cfg['source']='workspace';cfg['source_notice']='CPU fixture registered defaults';cfg['workspace_id']=w['workspace_id']
s['catalog'].list=lambda wid,refresh=False:{'tasks':[{'task_id':cfg['task_id'],'title':cfg['title']}],'source':'workspace'}
s['catalog'].config=lambda wid,task:copy.deepcopy(cfg)
s['training'].devices=lambda:{'devices':[{'index':1,'uuid':'GPU-CPU-FIXTURE','name':'CPU fixture','memory_used_mb':0,'memory_total_mb':10000,'utilization_percent':0}],'notice':'CPU browser fixture, not GPU training','training_enabled':True}
record_dir=repo/'logs/baseline';record_dir.mkdir(parents=True)
baseline=begin_run(record_dir,task_id=cfg['task_id'],policy_name='saved-baseline',experiment_name='CPU fixture',algorithm='PPO',effective_config={'agent':{'run_name':'saved-baseline','max_iterations':100,'algorithm':{'class_name':'PPO','learning_rate':.0007},'actor':{'hidden_dims':[32,16],'activation':'relu'}},'env':{'scene':{'num_envs':128},'rewards':{'balance':{'weight':.75}}},'training':{'gpu_index':0}},planned_iterations=100)
# All fake run snapshots still read the frozen, per-record configuration file.
def snapshot(wid,rid):
 run=s['runs'].get(wid,rid);directory=Path(run['run_path']);manifest=json.loads((directory/'manifest.json').read_text());values,sources,weights,warnings=read_config(directory,manifest)
 return {'workspace_id':wid,'run_id':rid,'task_id':manifest['task_id'],'policy_name':manifest['policy_name'],'source':'tensorboard','server_time':'2026-10-10T00:00:00Z','connection_state':'connected','run_state':manifest['run_state'],'last_metric_at':None,'iteration':{'raw_index':2,'start_index':0,'completed_this_run':3,'planned_this_run':manifest['iteration']['planned_this_run']},'metrics':[],'history':[],'effective_config':values,'reward_weights':weights,'config_sources':sources,'observations':['CPU browser fixture; no training or inference'],'run_path':str(directory)}
s['runs'].snapshot=snapshot
worker=out/'training_cpu_fixture.py'
worker.write_text('''import json,os,signal,sys,time\nfrom pathlib import Path\ns=json.loads(Path(sys.argv[1]).read_text());d=Path(s['log_base'])/s['job_id'];d.mkdir(parents=True);(d/'params').mkdir();rid='run-'+s['job_id'][6:];(d/'params/effective_config.json').write_text(json.dumps(s['requested_config']));(d/'manifest.json').write_text(json.dumps({'task_id':s['task_id'],'policy_name':s['policy_name'],'run_id':rid,'run_state':'running','iteration':{'counter_kind':'zero_based_absolute','start_index':0,'planned_this_run':s['planned_iterations']}}))\np=Path(sys.argv[1]).parent/'progress.json'\ndef write(status):\n t=p.with_suffix('.pending');t.write_text(json.dumps({'run_path':str(d),'run_id':rid,'status':status,'message':'CPU fixture, no GPU','progress':{'completed_this_run':3,'planned_this_run':s['planned_iterations'],'eta_seconds':123,'estimated_end_at':time.time()+123}}));os.replace(t,p)\ndef stop(*a):write('stopped');sys.exit(0)\nsignal.signal(signal.SIGINT,stop);write('running');print('CPU fixture worker only',flush=True)\nwhile True:time.sleep(.05)\n''')
manager=s['training_manager'];manager.worker_command=lambda job,request:[sys.executable,'-u',str(worker),str(request)]
server=StudioServer(('127.0.0.1',0),s,root/'web');threading.Thread(target=server.serve_forever,daemon=True).start()
base='http://127.0.0.1:5181/session/'+a.session

def call(path,data=None):
 r=urllib.request.Request(base+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'})
 with urllib.request.urlopen(r,timeout=30) as response:return json.load(response)['value']
def js(script):return call('/execute/sync',{'script':script,'args':[]})
def click(selector):js('document.querySelector('+json.dumps(selector)+').click()')
def value(selector,text):js('const e=document.querySelector('+json.dumps(selector)+');e.value='+json.dumps(str(text))+';e.dispatchEvent(new Event("input",{bubbles:true}));e.dispatchEvent(new Event("change",{bubbles:true}));')
def wait(script):
 end=time.monotonic()+20
 while time.monotonic()<end:
  if js(script):return
  time.sleep(.1)
 raise AssertionError(script)
try:
 call('/window/rect',{'width':1500,'height':1100});call('/url',{'url':f'http://127.0.0.1:{server.server_port}/'})
 wait("return Array.from(document.querySelector('#workspace-select').options).some(o=>o.value==="+json.dumps(w['workspace_id'])+")")
 js("window.__trainingErrors=[];addEventListener('error',e=>window.__trainingErrors.push(e.message));addEventListener('unhandledrejection',e=>window.__trainingErrors.push(String(e.reason)))")
 value('#workspace-select',w['workspace_id']);wait("return document.querySelector('[data-record-path=\"env.scene.num_envs\"]')?.textContent==='128'")
 assert js("return document.querySelectorAll('#view input[data-path]').length")==0
 assert js("return document.querySelector('#record-network').textContent")=='32 → 16 · relu'
 assert js("return document.querySelector('#record-rewards').textContent.includes('0.75')")
 assert js("return document.querySelector('[data-nav=training]')") is None
 common=js("return Array.from(document.querySelector('[data-record-section=common]').querySelectorAll('[data-record-path]')).map(e=>e.dataset.recordPath)")
 assert all('wandb' not in path and 'resume' not in path for path in common)
 js("document.querySelector('[data-record-section=common]').open=true")
 time.sleep(.2)
 assert js("return document.querySelector('[data-record-section=common]').open")
 assert js("return !document.querySelector('[data-record-section=all]')")
 assert js("const c=document.querySelector('#record-parameters').getBoundingClientRect(), f=document.querySelector('[data-record-path=\"env.scene.num_envs\"]').getBoundingClientRect();return f.left-c.left>=17")
 js("document.querySelector('[data-record-section=common]').open=false")
 (out/'overview-record.png').write_bytes(base64.b64decode(call('/screenshot')))
 click('[data-nav=drafts]');wait("return !!document.querySelector('#training-gpu') && document.querySelector('#training-gpu').options.length===2")
 assert js("return document.querySelector('input[data-path=\"env.scene.num_envs\"]').value")=='128'
 assert js("return document.querySelector('input[data-path=\"agent.algorithm.learning_rate\"]').value")=='0.0007'
 value('input[data-path="agent.run_name"]','web-cpu-check');value('input[data-path="agent.max_iterations"]',12);value('input[data-path="env.scene.num_envs"]',64);value('input[data-path="agent.algorithm.learning_rate"]',.0002);value('#training-gpu',1)
 assert not js("return document.querySelector('#start-training').disabled")
 (out/'next-experiment.png').write_bytes(base64.b64decode(call('/screenshot')))
 click('#start-training');wait("return !!document.querySelector('.queue-select')")
 assert len(manager.refresh())==1
 wait("return document.querySelector('[data-record-path=\"env.scene.num_envs\"]')?.textContent==='64' && document.querySelector('#policy-name').textContent==='web-cpu-check' && document.querySelector('#record-parameters').textContent.includes('本次记录参数')")
 wait("return document.querySelector('.queue-table')?.textContent.includes('3 / 12')")
 assert js("return document.querySelector('.queue-table').textContent.includes('预计结束')")
 (out/'overview-queue.png').write_bytes(base64.b64decode(call('/screenshot')))
 # Manual selection must leave queue focus and restore the baseline's actual values.
 value('#run-select',baseline['run_id']);wait("return document.querySelector('[data-record-path=\"env.scene.num_envs\"]')?.textContent==='128'")
 click('.queue-select');wait("return document.querySelector('[data-record-path=\"env.scene.num_envs\"]')?.textContent==='64'")
 click('[data-training=log]');wait("return document.querySelector('#training-dialog').open")
 assert 'CPU fixture worker only' in js("return document.querySelector('.training-log').textContent")
 click('[data-training=close]');click('[data-training=stop]');wait("return document.querySelector('.queue-table').textContent.includes('已停止')")
 assert manager.refresh()[0]['status']=='stopped'
 assert js('return window.__trainingErrors')==[]
 result={'passed':True,'source':'CPU browser and worker fixtures; no GPU training','checks':['queue_embedded_in_overview','record_values_not_defaults','saved_network_and_reward','draft_fields_and_gpu_selection','http_start_with_exact_overrides','single_job_per_click','progress_and_eta','select_queue_and_record_switch','stdout_log','owned_stop','no_runtime_errors']}
 (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False))
finally:
 call('/url',{'url':'about:blank'})
 for job in manager.refresh():
  if job['status'] not in ('completed','stopped','failed','cancelled'):manager.stop(job['job_id'])
 manager.close()
 for child in manager.handles.values():
  try:child.wait(timeout=3)
  except Exception:child.kill();child.wait()
 server.shutdown();server.server_close();s['evaluation_manager'].close()
