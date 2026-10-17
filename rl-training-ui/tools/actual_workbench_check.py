"""Read-only-source model import and preflight; no simulation/rendering."""
import argparse,hashlib,json,urllib.request
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--output-dir',required=True);p.add_argument('--url',default='http://127.0.0.1:5180');a=p.parse_args()
out=Path(a.output_dir).resolve();root=Path(__file__).resolve().parents[1]
if out==root or root in out.parents:p.error('输出必须在工作区外')
out.mkdir(parents=True,exist_ok=True)
base=a.url+'/api/v1/workspaces/ws-87a83184c287'
def request(tail,body=None):
 r=urllib.request.Request(base+tail,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'})
 with urllib.request.urlopen(r,timeout=60) as f:return json.load(f)['data']
tid='Mjlab-SitStand-Flat-MicroDuck';native=next(m for m in request('/models') if m['source']=='registered' and m['task_id']==tid)
native_detail=request('/models/'+native['model_id'])
source=Path('/home/renatus/microduck-sim-clean-czq/src/mjlab_microduck/robot/microduck/robot_groundcontact.xml')
original_hash=hashlib.sha256(source.read_bytes()).hexdigest()
imported=request('/models',{'name':'GroundContact · 导入核对','task_id':tid,'xml_path':str(source)})
assert imported['inspection_status']=='ready',imported
assert imported['interface_sha256']==native_detail['interface_sha256']
assert imported['model_sha256']==native_detail['model_sha256']
assert hashlib.sha256(source.read_bytes()).hexdigest()==original_hash
assert imported['actuator_groups'][0]['delay_ms']==[15.,30.]
assert imported['total_power_limit_w'] is None
inventory=request('/runs/run-39a078acf262/checkpoints')['checkpoints']
selected=next(c for c in inventory if c['filename']=='model_9500.pt')
for model in [native,imported]:
 preflight=request('/visualizations/preflight',{'run_id':'run-39a078acf262','task_id':tid,'checkpoint_id':selected['checkpoint_id'],'model_id':model['model_id'],'seed':42,'sim_seconds':1})
 assert preflight['model']['model_id']==model['model_id']
 assert preflight['task_binding']=='explicit_test_only'
 assert preflight['model']['task_id']==tid
result={'passed':True,'checkpoint_count':len(inventory),'native_model_id':native['model_id'],'imported_model_id':imported['model_id'],'model_sha256':native_detail['model_sha256'],'joint_count':len(native_detail['joints']),'actuator_count':len(native_detail['actuators']),'delay_ms':[15,30],'source_retained':True,'gpu_started':False}
(out/'actual-model-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False))
