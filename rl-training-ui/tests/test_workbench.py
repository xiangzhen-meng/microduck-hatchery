"""Positive model/checkpoint/IPC checks; fixtures are not GPU simulations."""
import hashlib,json,os,sys,tempfile,time,unittest,urllib.request,threading,struct
from pathlib import Path
from server.app import make_services,ROOT
from server.routing import StudioServer
from server.processes.evaluation_manager import EvaluationManager
from test_studio import check_schema

class WorkbenchTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(prefix='rl-ui-workbench-');self.base=Path(self.tmp.name)
  self.repo=self.base/'source';(self.repo/'src/mjlab_microduck').mkdir(parents=True)
  self.s=make_services('readonly',self.base/'state')
  self.w=self.s['workspaces'].add({'repo_path':str(self.repo)});self.wid=self.w['workspace_id']
  self.s['catalog'].list=lambda wid:{'tasks':[{'task_id':'Registered-MicroDuck','title':'真实注册接口的 CPU 测试夹具'}]}
 def tearDown(self):self.s['evaluation_manager'].close();self.tmp.cleanup()
 def record(self):
  directory=self.repo/'logs/experiment/run';(directory/'params').mkdir(parents=True)
  (directory/'params/agent.yaml').write_text('run_name: policy_a\n')
  for name in ['model_0.pt','model_500.pt','model_1000.pt','export/policy.pt']:
   p=directory/name;p.parent.mkdir(exist_ok=True);p.write_bytes(b'CPU file inventory fixture');os.utime(p,(time.time()-10,)*2)
  return directory,self.s['runs'].list(self.wid)[0]
 def test_all_saved_pt_are_scoped_and_source_is_immutable(self):
  directory,run=self.record();before={p.relative_to(directory).as_posix():p.read_bytes() for p in directory.rglob('*') if p.is_file()}
  data=self.s['checkpoints'].list(self.wid,run['run_id']);items=data['checkpoints']
  self.assertEqual({p['filename'] for p in items},{'model_0.pt','model_500.pt','model_1000.pt','export/policy.pt'})
  self.assertEqual(items[0]['iteration'],1000);self.assertEqual(len({p['checkpoint_id'] for p in items}),4)
  check_schema(self.s['evaluation_profiles'].get(self.wid,'Registered-MicroDuck','registered-play-v1'),'evaluation-profile')
  for item in items:
   check_schema(item,'checkpoint')
   path,meta=self.s['checkpoints'].resolve(self.wid,run['run_id'],item['checkpoint_id'])
   target=self.base/item['checkpoint_id'];digest=EvaluationManager._freeze(path,target,meta['identity'])
   self.assertEqual(digest,hashlib.sha256(path.read_bytes()).hexdigest())
  self.assertEqual(before,{p.relative_to(directory).as_posix():p.read_bytes() for p in directory.rglob('*') if p.is_file()})
 def test_import_copies_referenced_assets_without_source_changes(self):
  root=self.base/'model-source';root.mkdir();(root/'parts').mkdir();(root/'assets').mkdir()
  (root/'robot.xml').write_text('<mujoco><include file="parts/body.xml"/><compiler meshdir="assets"/><asset><mesh name="mesh" file="foot.stl"/></asset></mujoco>')
  (root/'parts/body.xml').write_text('<mujoco><worldbody><body name="root"/></worldbody></mujoco>')
  (root/'assets/foot.stl').write_bytes(b'asset-copy fixture')
  before={p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob('*') if p.is_file()}
  entry=self.s['models'].repository.import_files(self.wid,{'xml_path':str(root/'robot.xml'),'task_id':'Registered-MicroDuck'})
  copied=Path(entry['xml_path']).parent
  self.assertEqual(entry['asset_count'],3)
  self.assertEqual(before,{p.relative_to(copied).as_posix():p.read_bytes() for p in copied.rglob('*') if p.is_file()})
  self.assertEqual(before,{p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob('*') if p.is_file()})
  self.assertEqual(self.s['models'].get(self.wid,entry['model_id'])['task_id'],'Registered-MicroDuck')
 def test_model_details_keep_catalog_source_and_parameter_source(self):
  from unittest.mock import patch
  mid=self.s['models'].native_id('Registered-MicroDuck')
  data={'source':'compiled-task-entity','compiled_path':str(self.base/'model.mjb'),'model_sha256':'a'*64,'interface_sha256':'b'*64,'entity_name':'robot'}
  with patch('server.services.models.probe',return_value=data) as reader:
   first=self.s['models'].details(self.wid,mid)
   second=self.s['models'].details(self.wid,mid)
  self.assertEqual(reader.call_count,1)
  self.assertEqual(first['source'],'registered')
  self.assertEqual(first['parameter_source'],'compiled-task-entity')
  self.assertEqual(first,second)
  self.assertEqual(self.s['models'].selection(self.wid,mid,'Registered-MicroDuck')['model_id'],mid)
 def test_native_models_use_registered_ids_without_robot_name_filter(self):
  from unittest.mock import patch
  tid='Mjlab-Velocity-Flat-XgoDuck'
  self.s['catalog'].list=lambda wid:{'tasks':[{'task_id':tid,'title':tid}]}
  models=self.s['models'].list(self.wid)
  self.assertEqual(len(models),1)
  self.assertEqual(models[0]['task_id'],tid)
  self.assertEqual(models[0]['source'],'registered')
  data={'source':'compiled-task-entity','compiled_path':str(self.base/'model.mjb'),'model_sha256':'a'*64,'interface_sha256':'b'*64,'entity_name':'robot'}
  with patch('server.services.models.probe',return_value=data) as reader:
   selected=self.s['models'].selection(self.wid,models[0]['model_id'],tid)
  self.assertEqual(selected['task_id'],tid)
  self.assertIn(tid,reader.call_args.args[2])
 def test_model_identity_tracks_xml_and_mesh_updates(self):
  from adapters.model_revision import model_revision
  assets=self.repo/'src/assets';assets.mkdir()
  xml=assets/'robot.xml';mesh=assets/'foot.stl';parameters=assets/'motor.json'
  xml.write_text('<mujoco/>');mesh.write_bytes(b'original')
  first=model_revision(self.repo)
  xml.write_text('<mujoco model="updated"/>');second=model_revision(self.repo)
  mesh.write_bytes(b'updated mesh');third=model_revision(self.repo)
  self.assertNotEqual(first,second);self.assertNotEqual(second,third)
  parameters.write_text('{"kp":5}');fourth=model_revision(self.repo)
  parameters.write_text('{"kp":6}');fifth=model_revision(self.repo)
  self.assertNotEqual(third,fourth);self.assertNotEqual(fourth,fifth)
 def test_owned_worker_frames_controls_and_http_contract(self):
  worker=self.base/'ipc_fixture.py'
  worker.write_text('''import json,os,struct,sys,time
from pathlib import Path
s=json.loads(Path(sys.argv[1]).read_text());f=os.fdopen(int(os.environ['RL_UI_CHANNEL_FD']),'wb',buffering=0)
def send(x,b=b''):
 x['payload_size']=len(b);j=json.dumps(x).encode();f.write(struct.pack('!I',len(j))+j+b)
send({'kind':'status','status':'paused','message':'CPU IPC fixture','generation':1})
seq=0;generation=1
for command in [None,*[]]:
 seq+=1;send({'kind':'frame','session_id':s['session_id'],'generation':1,'frame_seq':seq,'episode':1,'control_step':0,'sim_time':0,'diagnostics':{'source':'CPU IPC fixture'}},b'fixture PNG transport bytes')
for line in sys.stdin:
 c=json.loads(line);seq+=1
 if c['action']=='reset':
  generation+=1;send({'kind':'status','status':'paused','message':'CPU generation fixture','generation':generation})
  send({'kind':'frame','session_id':s['session_id'],'generation':generation-1,'frame_seq':seq,'episode':1,'control_step':0,'sim_time':0,'diagnostics':{'source':'CPU late old render fixture'}},b'old frame')
  seq+=1
 send({'kind':'frame','session_id':s['session_id'],'generation':generation,'frame_seq':seq,'episode':1,'control_step':seq-1,'sim_time':(seq-1)*.02,'diagnostics':{'source':'CPU IPC fixture'}},b'fixture PNG transport bytes')
''')
  model=self.base/'compiled.mjb';model.write_bytes(b'CPU metadata fixture')
  manager=self.s['evaluation_manager'];manager.worker_command=lambda s,r:[sys.executable,'-u',str(worker),str(r)]
  spec={'kind':'model','workspace_id':self.wid,'repo_path':str(self.repo),'model':{'compiled_path':str(model),'model_sha256':hashlib.sha256(model.read_bytes()).hexdigest()},'profile':{'max_wall_seconds':30}}
  session=manager.create(spec,None,None);sid=session['session_id']
  deadline=time.monotonic()+5
  while time.monotonic()<deadline and manager.get(self.wid,sid)['frame_seq']<1:time.sleep(.02)
  current=manager.get(self.wid,sid);self.assertEqual(current['status'],'paused');self.assertEqual(current['frame_seq'],1)
  check_schema(manager.public(current),'visualization-session')
  command={'action':'camera','mode':'reset','generation':1,'command_id':'one-command'}
  check_schema(command,'visualization-control')
  self.assertEqual(manager.command(self.wid,sid,command),manager.command(self.wid,sid,command))
  server=StudioServer(('127.0.0.1',0),self.s,ROOT/'web');threading.Thread(target=server.serve_forever,daemon=True).start()
  try:
   base=f'http://127.0.0.1:{server.server_port}/api/v1/workspaces/{self.wid}/visualizations/{sid}'
   with urllib.request.urlopen(base+'/frame?after_seq=0') as r:
    seq=int(r.headers['X-frame-seq']);self.assertEqual(r.headers['X-session-id'],sid);self.assertEqual(r.read(),b'fixture PNG transport bytes')
   with urllib.request.urlopen(base+f'/state?frame_seq={seq}') as r:
    data=json.load(r)['data'];check_schema(data,'visualization-frame');self.assertEqual(data['frame_seq'],seq);self.assertEqual(data['generation'],1)
   with urllib.request.urlopen(base+'/stream?after_seq=0',timeout=5) as response:
    def packet():
     size=struct.unpack('!I',response.read(4))[0];meta=json.loads(response.read(size));payload=response.read(meta['payload_size']);return meta,payload
    state,_=packet();self.assertEqual(state['kind'],'session')
    frame,payload=packet();check_schema(frame,'visualization-frame');self.assertEqual(payload,b'fixture PNG transport bytes')
    command2={'action':'camera','mode':'orbit','dx':4,'generation':1,'command_id':'stream-camera'}
    manager.command(self.wid,sid,command2)
    following,_=packet();self.assertEqual(following['kind'],'frame');self.assertGreater(following['frame_seq'],frame['frame_seq'])
   manager.command(self.wid,sid,{'action':'reset','generation':1,'command_id':'reset-generation'})
   deadline=time.monotonic()+3
   while time.monotonic()<deadline and current['frame_seq']<5:time.sleep(.01)
   self.assertEqual(current['generation'],2)
   self.assertNotIn(4,current['_frames'])
   self.assertEqual(current['_frames'][5][0]['generation'],2)
   manager.stop(self.wid,sid)
   manager.close();self.assertIsNotNone(current['_process'].poll());self.assertEqual(current['status'],'stopped')
  finally:server.shutdown();server.server_close()
