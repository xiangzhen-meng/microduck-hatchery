"""Read-only actual-workspace browser checks; never click GPU start/preview."""
import argparse,base64,json,time,urllib.request
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--session',required=True);p.add_argument('--output-dir',required=True);p.add_argument('--url',default='http://127.0.0.1:5180');a=p.parse_args()
out=Path(a.output_dir).resolve();root=Path(__file__).resolve().parents[1]
if out==root or root in out.parents:p.error('输出必须在工作区外')
out.mkdir(parents=True,exist_ok=True);base='http://127.0.0.1:5181/session/'+a.session

def call(path,data=None):
 r=urllib.request.Request(base+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'})
 with urllib.request.urlopen(r,timeout=35) as f:return json.load(f)['value']
def js(script):return call('/execute/sync',{'script':script,'args':[]})
def click(selector):js('document.querySelector('+json.dumps(selector)+').click()')
def set_value(selector,value):js('const e=document.querySelector('+json.dumps(selector)+');e.value='+json.dumps(value)+';e.dispatchEvent(new Event("change",{bubbles:true}))')
def wait(script,seconds=45):
 deadline=time.monotonic()+seconds
 while time.monotonic()<deadline:
  if js(script):return
  time.sleep(.1)
 raise AssertionError('浏览器条件超时：'+script)
def shot(name):(out/name).write_bytes(base64.b64decode(call('/screenshot')))
try:
 call('/window/rect',{'width':1540,'height':1250});call('/url',{'url':a.url})
 wait("return document.querySelector('#workspace-select')?.options.length>1")
 set_value('#workspace-select','ws-87a83184c287')
 wait("return document.querySelector('#workspace-select')?.value==='ws-87a83184c287'")
 js("window.__wbErrors=[];window.addEventListener('error',e=>window.__wbErrors.push(e.message));window.addEventListener('unhandledrejection',e=>window.__wbErrors.push(String(e.reason)))")
 click('[data-nav=workbench]');wait("return document.querySelector('#wb-task')?.options.length>1")
 assert js("return document.querySelector('[data-nav=workbench]').textContent.trim()")=='3D 工作台'
 set_value('#wb-task','Mjlab-SitStand-Flat-MicroDuck')
 wait("return document.querySelector('#wb-binding')?.textContent.includes('已核对任务接口')")
 assert js("return document.querySelector('#wb-run').options.length") == 1
 assert js("return document.querySelector('[data-wb=start]').disabled")
 set_value('#wb-record-source','unknown')
 wait("return document.querySelector('#wb-run').options.length===10")
 set_value('#wb-run','run-39a078acf262')
 wait("return document.querySelector('#wb-checkpoint').options.length===28")
 with urllib.request.urlopen(a.url+'/api/v1/workspaces/ws-87a83184c287/runs/run-39a078acf262/checkpoints') as f:inventory=json.load(f)['data']['checkpoints']
 expected={c['filename'] for c in inventory};actual=set(js("return Array.from(document.querySelector('#wb-checkpoint').options).slice(1).map(o=>o.textContent)"));assert expected==actual
 old=next(c for c in inventory if c['filename']=='model_3000.pt');set_value('#wb-checkpoint',old['checkpoint_id'])
 assert not js("return document.querySelector('[data-wb=start]').disabled")
 assert '任务 ID 未记录' in js("return document.querySelector('#wb-record-note').textContent")
 js("document.querySelector('#wb-quick-detail').open=true")
 assert '15 → 30 ms' in js("return document.querySelector('#wb-model-summary').textContent")
 shot('policy-selection.png')
 click('#wb-model-tab');wait("return document.querySelectorAll('#ml-detail [data-joint-index]').length===15");assert js("return document.querySelector('#wb-model-tab').getAttribute('aria-selected')")=='true'
 assert js("return document.querySelectorAll('#ml-detail [data-joint-index]').length") == 15
 assert '未配置' in js("return document.querySelector('#ml-detail').textContent")
 assert js("return document.querySelector('#wb-checkpoint').value")==old['checkpoint_id']
 policy_model=js("return document.querySelector('#wb-model').value")
 alternate=js("return Array.from(document.querySelector('#ml-model').options).find(o=>o.value&&o.value!==document.querySelector('#ml-model').value).value")
 set_value('#ml-model',alternate)
 wait("return document.querySelector('#ml-source').textContent.includes('SHA') && document.querySelectorAll('#ml-detail [data-joint-index]').length>0")
 assert js("return document.querySelector('#wb-model').value")==policy_model
 assert js("return document.querySelector('#md-joints').hidden===false && document.querySelectorAll('.joint-card').length===0")
 click('[data-md-region=left]')
 assert js("return Array.from(document.querySelectorAll('[data-joint-index]')).filter(e=>!e.hidden).every(e=>e.dataset.part==='left')")
 shot('model-detail.png')
 set_value('#md-kind','passive')
 assert js("return Array.from(document.querySelectorAll('[data-joint-index]')).filter(e=>!e.hidden).every(e=>e.dataset.kind==='passive')")
 click('[data-md-tab=drive]');shot('model-drivers.png')
 click('[data-md-tab=joints]');shot('model-overview.png')
 assert js("return document.querySelector('#wb-policy-context').hidden && document.querySelector('#wb-policy-layout').hidden")
 assert js("return !!document.querySelector('#ml-model')")
 assert js("return document.querySelector('#connection-status').textContent.trim()")=='3D 工作台'
 assert '单步奖励' not in js("return document.querySelector('#wb-model-panel').textContent")
 assert '测试任务' not in js("return document.querySelector('#wb-model-panel').textContent")
 click('[data-ml=import]');assert js("return document.querySelector('#ml-import-dialog').open")
 shot('model-import.png');click('[data-ml=close-import]')
 click('#wb-policy-tab');assert js("return document.querySelector('#wb-model').value")==policy_model
 assert js("return document.querySelector('#wb-checkpoint').value")==old['checkpoint_id']
 click('[data-nav=history]');wait("return document.querySelectorAll('[data-action=visualize-run]').length===9")
 click('[data-action=visualize-run][data-run=run-39a078acf262]');wait("return document.querySelector('#wb-checkpoint')?.options.length===28")
 assert js("return document.querySelector('#wb-task').value")==''
 assert js("return document.querySelector('[data-wb=start]').disabled")
 call('/window/rect',{'width':560,'height':1100});time.sleep(.2);shot('narrow.png')
 assert js('return document.documentElement.scrollWidth<=innerWidth')
 assert js('return window.__wbErrors')==[],js('return window.__wbErrors')
 result={'passed':True,'pt_count':len(inventory),'checks':['independent_navigation','two_independent_tabs','model_page_has_no_policy_controls','strict_task_record_filter','explicit_unknown_task','all_saved_pt','select_old_pt','model_region_groups','active_passive_filter','driver_summary','model_limits_sources','import_entry','independent_model_selection','tab_keeps_selection','record_to_workbench','narrow_no_page_overflow','no_runtime_errors'],'gpu_started':False}
 (out/'browser-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False))
finally:call('/url',{'url':'about:blank'})
