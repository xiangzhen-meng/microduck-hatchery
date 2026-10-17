import { esc } from '../components/dom.js';
import { enhanceSelects } from '../components/select.js';
import { modelLibraryShell } from '../views/model-library.js';
import { modelDetail } from '../views/model-detail.js';
import { createModelExplorer } from './model-explorer.js';
import { ViewerTransport } from '../viewer/transport.js';
const option=(value,label,description='')=>`<option value="${esc(value)}" data-description="${esc(description)}">${esc(label)}</option>`;
export function createModelLibrary({catalogChanged}){
 let host,transport,active=false,version=0,selection=0,models=[],tasks=[],modelId='',detail=null,explorer;
 const el=id=>host?.querySelector('#ml-'+id);
 function options(){
  el('model').innerHTML=option('','选择机体模型')+models.map(m=>option(m.model_id,m.source==='registered'?(m.task_id+' · 原生机体'):m.name,m.source==='registered'?'任务注册模型与执行器配置':m.task_id?'已导入 · 配置来源 '+m.task_id:'独立 MJCF 模型')).join('');
  el('model').value=modelId;enhanceSelects(host);
 }
 async function read(){
  const ticket=++selection,mid=modelId;detail=null;el('message').textContent='';
  el('detail').innerHTML='<p class="muted">正在读取模型细节与配置…</p>';el('source').textContent='';
  if(!mid){el('detail').innerHTML=modelDetail(null);return;}
  try{
   const data=await transport.request('/models/'+encodeURIComponent(mid));
   if(!active||ticket!==selection||modelId!==mid)return;
   detail=data;el('detail').innerHTML=modelDetail(data);explorer.reset();
   el('source').textContent=`${data.source==='registered'?'任务原生机体':'导入模型'} · ${data.task_id?'配置来源 '+data.task_id:'独立 MJCF'} · SHA ${data.model_sha256.slice(0,16)}…`;
  }catch(e){if(active&&ticket===selection&&e.name!=='AbortError')el('message').textContent=e.message;}
 }
 async function mount(container,wid,initialModel){
  if(active&&host===container)return;
  unmount();host=container;active=true;transport=new ViewerTransport(wid);const ticket=++version;
  host.innerHTML=modelLibraryShell();explorer=createModelExplorer(el('detail')); host.addEventListener('change',change);host.addEventListener('click',click);host.addEventListener('submit',submit);
  try{
   const [inventory,catalog]=await Promise.all([transport.request('/models'),transport.request('/catalog')]);
   if(!active||ticket!==version)return;
   models=inventory;tasks=catalog.tasks;
   if(!models.some(m=>m.model_id===modelId))modelId=models.some(m=>m.model_id===initialModel)?initialModel:models[0]?.model_id||'';
   options();el('import-task').innerHTML=option('','独立模型（无任务配置）')+tasks.map(t=>option(t.task_id,t.title||t.task_id)).join('');
   await read();
  }catch(e){if(active&&ticket===version&&e.name!=='AbortError')el('message').textContent=e.message;}
 }
 function unmount(){
  if(!active)return;active=false;++version;++selection;transport?.api.cancel('metadata');
  explorer?.destroy();host?.removeEventListener('change',change);host?.removeEventListener('click',click);host?.removeEventListener('submit',submit);host=null;
 }
 function change(event){if(event.target.id==='ml-model'){modelId=event.target.value;void read();}}
 function click(event){
  const action=event.target.closest('[data-ml]')?.dataset.ml;
  if(action==='import'){el('import-task').value=detail?.task_id||'';el('import-dialog').showModal();enhanceSelects(el('import-dialog'));}
  else if(action==='close-import')el('import-dialog').close();
 }
 async function submit(event){
  if(event.target.id!=='ml-import-form')return;event.preventDefault();const form=event.target,button=form.querySelector('[type=submit]'),ticket=version;
  button.disabled=true;el('import-error').textContent='正在导入资源并核对模型配置…';
  try{
   const imported=await transport.request('/models','POST',Object.fromEntries(new FormData(form)),'import');
   if(!active||ticket!==version)return;
   models=await transport.request('/models');if(!active||ticket!==version)return;
   modelId=imported.model_id;el('import-dialog').close();options();catalogChanged(models);await read();
   if(imported.inspection_error)el('message').textContent=imported.inspection_error;
  }catch(e){if(active&&ticket===version)el('import-error').textContent=e.message;}
  finally{if(button.isConnected)button.disabled=false;}
 }
 return {mount,unmount};
}
