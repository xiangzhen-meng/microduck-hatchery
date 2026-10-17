import { esc } from '../components/dom.js';
import { enhanceSelects } from '../components/select.js';
import { tasksByRecentRun } from '../components/task-options.js';
import { workbenchShell } from '../views/workbench.js';
import { frameTracking, updateFrameTracking } from '../views/frame-tracking.js';
import { modelSummary, display } from '../views/model-detail.js';
import { ViewerTransport, newCommandId } from '../viewer/transport.js';
import { createModelLibrary } from './model-library.js';
import { createPresenter } from '../viewer/presenter.js';
import { createVideoRecorder } from '../viewer/recording.js';
import { createViewerRecording } from './viewer-recording.js';
import { createTaskCommands } from './task-commands.js';
import { createTaskResets } from './task-resets.js';
import { createDisturbances, disturbanceSummary } from './disturbances.js';
import { bindCamera } from '../viewer/input.js';
const ended=new Set(['stopped','failed','finished']);
const option=(value,label,description='')=>`<option value="${esc(value)}" data-description="${esc(description)}">${esc(label)}</option>`;
const measured=value=>typeof value==='number'&&Number.isFinite(value)?display(value):'—';
export function createWorkbench() {
 let active=false,wid,transport,tab='policy',runs=[],tasks=[],models=[],checkpoints=[],detail=null,session=null;
 let testTask='',modelId='',recordSource='linked',policyFilter='',runId='',checkpointId='',seed=42,seconds=30,timed=false;
 let epoch=0,recordVersion=0,modelVersion=0,pollController,pollTimer,unbind,presenter,recordingUI,commandUI,resetUI,disturbanceUI,busy=false,detailBusy=false,currentFrame=null,paintTimes=[];
 const videoRecorder=createVideoRecorder(),recordingPreferences={auto:false,format:'webm'};
 const library=createModelLibrary({catalogChanged(inventory){models=inventory;if(active)renderContext();}});
 const root=()=>document.querySelector('#view');const el=id=>document.getElementById('wb-'+id);
 const selectedRun=()=>runs.find(r=>r.run_id===runId);
 const policy=r=>r.policy_name||r.title;
 const baseRecords=()=>runs.filter(r=>recordSource==='unknown'?!r.task_id:Boolean(testTask)&&r.task_id===testTask);
 const records=()=>baseRecords().filter(r=>!policyFilter||policy(r)===policyFilter);
 const eligibleModels=()=>models.filter(m=>testTask?m.task_id===testTask:!m.task_id);
 function message(text,error=false){if(el('message')){el('message').textContent=text;el('message').classList.toggle('form-error',error);}}
 function syncControls(){
  if(!active||!el('status'))return;
  const ready=session&&['paused','running'].includes(session.status);commandUI?.setReady(Boolean(ready));resetUI?.setReady(Boolean(ready));disturbanceUI?.setReady(Boolean(ready));
  const validStart=Boolean(!session&&!busy&&!detailBusy&&detail&&detail.task_id===testTask&&testTask&&runId&&checkpointId&&checkpoints.find(c=>c.checkpoint_id===checkpointId)?.ready&&Number.isInteger(seed)&&seed>=0&&seed<=2147483647&&(!timed||(Number.isFinite(seconds)&&seconds>=1)));
  root().querySelectorAll('[data-wb]').forEach(button=>{
   const action=button.dataset.wb;
   if(action==='start')button.disabled=!validStart;
   else if(action==='stop')button.disabled=!session||ended.has(session.status);
   else if(action==='refresh')button.disabled=Boolean(session)||busy;
   else if(['resume','pause','step','reset'].includes(action))button.disabled=!ready||(['resume','step'].includes(action)&&Boolean(currentFrame?.diagnostics.terminal));
   else if(action.startsWith('camera-'))button.disabled=!ready;
  });
  for(const name of ['context','selectors'])el(name)?.querySelectorAll('select,input').forEach(input=>input.disabled=Boolean(session)||busy);
  el('status').textContent=session?({starting:'加载中',paused:'已暂停',running:'测试中',stopped:'已停止',failed:'加载失败',finished:'已结束'})[session.status]||session.status:'尚未开始';
  recordingUI?.sync();enhanceSelects(root());
 }
 function renderContext(){
  if(!active)return;
  el('context').innerHTML=`<div class="workbench-context-grid"><label>测试任务<select id="wb-task">${option('','明确选择测试任务')}${tasksByRecentRun(tasks,runs).map(t=>option(t.task_id,t.title||t.task_id)).join('')}</select></label><label>测试模型<select id="wb-model">${option('','选择对应模型')}${eligibleModels().map(m=>option(m.model_id,m.name,m.source==='registered'?'当前任务原生模型':'已导入 · '+(m.task_id||'独立模型'))).join('')}</select></label></div>`;
  el('task').value=testTask;el('model').value=modelId;
  el('binding').textContent=detailBusy?'正在编译并核对模型参数…':detail?`${detail.source==='registered'?'任务原生模型':'用户导入模型'} · ${detail.task_id?'已核对任务接口，策略维度与归一化会在加载时严格检查':'独立模型；尚未绑定测试任务'} · ${detail.model_sha256.slice(0,16)}…`:'选择模型后核对来源及任务接口；不会根据策略文件名猜测模型。';
  syncControls();
 }
 function renderRecords(){
  if(!active)return;
  const filtered=records(),policies=[...new Set(baseRecords().map(policy))];
  el('selectors').innerHTML=`<div class="workbench-picker-grid"><label>记录来源<select id="wb-record-source">${option('linked','对应测试任务的记录')}${option('unknown','未归属任务的旧记录','需要明确选择本次测试任务，不改变历史归属')}</select></label><label>策略<select id="wb-policy">${option('','全部策略')}${policies.map(p=>option(p,p)).join('')}</select></label><label>实验记录 · ${filtered.length} 条<select id="wb-run">${option('','选择实验记录')}${filtered.map(r=>option(r.run_id,r.title,r.task_id||'任务 ID 未记录')).join('')}</select></label><label>保存的模型权重 · ${checkpoints.length} 个 .pt<select id="wb-checkpoint">${option('','选择 .pt')}${checkpoints.map(c=>option(c.checkpoint_id,c.filename,`${(c.size_bytes/1024/1024).toFixed(2)} MiB · ${c.ready?'可加载':'文件可能正在写入'}`)).join('')}</select></label></div><div class="workbench-test-grid"><label>测试场景<input readonly value="任务原生测试场景 · 干扰可调"></label><label>Seed<input id="wb-seed" type="number" min="0" max="2147483647" step="1" value="${esc(seed)}"></label><label>观察方式<select id="wb-duration-mode">${option('continuous','持续观察 · 手动停止')}${option('timed','定时停止')}</select>${timed?`<span class="small muted">仿真时长（s）</span><input id="wb-seconds" aria-label="仿真时长（s）" type="number" min="1" value="${esc(seconds)}">`:''}</label></div>`;
  el('duration-mode').value=timed?'timed':'continuous';
  for(const [id,value]of[['record-source',recordSource],['policy',policyFilter],['run',runId],['checkpoint',checkpointId]])el(id).value=value;
  const r=selectedRun();el('record-note').textContent=r?`${r.task_id?'记录归属：'+r.task_id:'任务 ID 未记录；测试任务仅用于本次测试，不写入历史归属。'} · ${r.run_path}`:recordSource==='linked'?'只列出与测试任务准确对应的记录。':'此列表只包含未归属的旧记录，请核实策略用途。';
  syncControls();
 }
 function setTab(next){
  tab=next;
  for(const kind of ['policy','model']){el(kind+'-tab').setAttribute('aria-selected',String(tab===kind));el(kind+'-tab').tabIndex=tab===kind?0:-1;el(kind+'-panel').hidden=tab!==kind;}
  el('policy-context').hidden=tab!=='policy';
  el('policy-layout').hidden=tab!=='policy';
  if(tab==='model') {
   if(session?.status==='running')void control({action:'pause'}).catch(e=>message(e.message,true));
   void library.mount(el('model-panel'),wid,modelId);
  }
  syncControls();
 }
 function clearFrame(){
  currentFrame=null;paintTimes=[];presenter?.clear();
  if(el('frame-tracking'))el('frame-tracking').innerHTML=frameTracking(null);
  if(el('frame-disturbances'))el('frame-disturbances').innerHTML='';
  if(el('image')){el('image').hidden=true;el('placeholder').hidden=false;}
  for(const name of['time','step','reward','frame','raw'])if(el(name))el(name).textContent='—';
 }
 async function readModel(){
  const version=++modelVersion,local=transport,mid=modelId;
  detail=null;detailBusy=Boolean(mid);renderContext();
  el('model-summary').innerHTML=modelSummary(null);
  if(!mid){detailBusy=false;return;}
  try{
   const data=await local.request(`/models/${encodeURIComponent(mid)}`);
   if(!active||local!==transport||version!==modelVersion||mid!==modelId)return;
   detail=data;el('model-summary').innerHTML=modelSummary(data);
  }catch(e){if(active&&local===transport&&version===modelVersion&&e.name!=='AbortError'){message(e.message,true);}}
  finally{if(active&&local===transport&&version===modelVersion){detailBusy=false;renderContext();}}
 }
 async function readCheckpoints(){
  const version=++recordVersion,local=transport,rid=runId;
  checkpoints=[];checkpointId='';clearFrame();renderRecords();if(!rid)return;
  const data=await local.request(`/runs/${encodeURIComponent(rid)}/checkpoints`);
  if(!active||local!==transport||version!==recordVersion||rid!==runId)return;
  checkpoints=data.checkpoints;checkpointId=checkpoints.find(c=>c.ready)?.checkpoint_id||'';renderRecords();message(data.notice||'模型权重列表已更新。');
 }
 async function stop(){
  void recordingUI?.stop();clearTimeout(pollTimer);pollController?.abort();const old=session;session=null;
  if(old)await transport.stop(old.session_id);syncControls();
 }
 function unmount(){
  if(!active)return;const old=session,local=transport;
  library.unmount();recordingUI?.destroy();recordingUI=null;presenter?.dispose();commandUI?.destroy();resetUI?.destroy();disturbanceUI?.destroy();active=false;++epoch;++recordVersion;++modelVersion;busy=false;session=null;clearTimeout(pollTimer);pollController?.abort();unbind?.();
  root()?.removeEventListener('change',onChange);root()?.removeEventListener('click',onClick);root()?.removeEventListener('keydown',onKey);
  local?.api.cancel('metadata');local?.api.cancel('poll');
  if(old)void local.stop(old.session_id,true).catch(()=>{});
 }
 async function mount(workspace,preselect){
  if(active&&wid===workspace.workspace_id&&el('viewport'))return;
  unmount();active=true;wid=workspace.workspace_id;transport=new ViewerTransport(wid);const version=++epoch;
  runs=[];tasks=[];models=[];checkpoints=[];detail=null;modelId='';testTask='';recordSource='linked';policyFilter='';runId='';checkpointId='';tab='policy';session=null;busy=false;detailBusy=false;currentFrame=null;
  root().innerHTML=workbenchShell(workspace);root().addEventListener('change',onChange);root().addEventListener('click',onClick);root().addEventListener('keydown',onKey);const rawDetails=el('raw').parentElement;rawDetails.addEventListener('toggle',()=>{if(active&&rawDetails.isConnected&&currentFrame&&rawDetails.open)showRaw(currentFrame);});
  presenter=createPresenter(el('image'),showFrame,e=>message(e.message,true),frame=>Boolean(active&&session&&frame.session_id===session.session_id&&frame.generation>=session.generation&&frame.frame_seq>(currentFrame?.frame_seq||0)));
  recordingUI=createViewerRecording(el('recording'),el('image'),videoRecorder,recordingPreferences,()=>({session,frame:currentFrame,taskId:testTask,checkpoint:checkpoints.find(c=>c.checkpoint_id===checkpointId)?.filename}),e=>message(e.message,true));
  commandUI=createTaskCommands(el('commands'),control,e=>message(e.message,true));commandUI.setProtocol(null);
  resetUI=createTaskResets(el('task-resets'),control,e=>message(e.message,true));resetUI.setProtocol(null);
  disturbanceUI=createDisturbances(el('disturbances'),control,e=>message(e.message,true),el('disturbance-status'));disturbanceUI.setProtocol(null);
  unbind=bindCamera(el('viewport'),command=>{if(session&&['paused','running'].includes(session.status))return control(command).catch(e=>message(e.message,true));});
  setTab(tab);
  try{
   const [inventory,catalog,library]=await Promise.all([transport.request('/runs'),transport.request('/catalog'),transport.request('/models')]);
   if(!active||version!==epoch)return;
   runs=inventory;tasks=catalog.tasks;models=library;
   const selectedRunId=typeof preselect==='string'?preselect:preselect?.run_id;
   const selectedCheckpoint=typeof preselect==='object'?preselect?.checkpoint_id:null;
   const r=runs.find(r=>r.run_id===selectedRunId);
   if(r){runId=r.run_id;testTask=r.task_id||'';recordSource=r.task_id?'linked':'unknown';}
   modelId=eligibleModels().find(m=>m.source==='registered')?.model_id||'';
   renderContext();renderRecords();
   await Promise.all([readModel(),readCheckpoints()]);
   if(active && version===epoch && selectedCheckpoint) {
    const selected=checkpoints.find(c=>c.checkpoint_id===selectedCheckpoint && c.ready);
    checkpointId=selected?.checkpoint_id || '';renderRecords();
    message(selected?'已选中 '+selected.filename:'所选权重当前不可加载，请刷新列表或重新选择。',!selected);
   }
  }catch(e){if(active&&version===epoch&&e.name!=='AbortError')message(e.message,true);}
 }
 async function onChange(event){
  const id=event.target.id;if(!id.startsWith('wb-')||session||busy)return;
  try{
   if(id==='wb-task'){
    testTask=event.target.value;policyFilter='';
    if(recordSource==='linked'&&selectedRun()?.task_id!==testTask)runId='';
    modelId=eligibleModels().find(m=>m.source==='registered')?.model_id||'';
    await Promise.all([readModel(),readCheckpoints()]);
   }else if(id==='wb-model'){modelId=event.target.value;clearFrame();await readModel();}
   else if(id==='wb-record-source'){recordSource=event.target.value;runId='';policyFilter='';await readCheckpoints();}
   else if(id==='wb-policy'){policyFilter=event.target.value;runId='';await readCheckpoints();}
   else if(id==='wb-run'){runId=event.target.value;await readCheckpoints();}
   else if(id==='wb-checkpoint'){checkpointId=event.target.value;clearFrame();syncControls();}
   else if(id==='wb-seed'){seed=event.target.value===''?NaN:Number(event.target.value);syncControls();}
   else if(id==='wb-duration-mode'){timed=event.target.value==='timed';renderRecords();}
   else if(id==='wb-seconds'){seconds=event.target.value===''?NaN:Number(event.target.value);syncControls();}
  }catch(e){if(e.name!=='AbortError')message(e.message,true);}
 }
 async function start(){
  if(busy||session)return;busy=true;syncControls();clearFrame();commandUI?.setProtocol(null);resetUI?.setProtocol(null);disturbanceUI?.setProtocol(null);const version=epoch,local=transport;
  try{
    const body={run_id:runId,checkpoint_id:checkpointId,task_id:testTask,model_id:modelId,profile_id:'registered-play-v1',seed,sim_seconds:timed?seconds:null};
    message('核对所选模型、任务和策略文件…');await local.request('/visualizations/preflight','POST',body,'start');
    if(!active||version!==epoch)return;
    const created=await local.request('/visualizations','POST',body,'start');
   if(!active||version!==epoch){await local.stop(created.session_id);return;}
   session=created;message(created.message);syncControls();void poll(version);
  }catch(e){if(active&&version===epoch&&e.name!=='AbortError')message(e.message,true);}
  finally{if(active&&version===epoch){busy=false;syncControls();}}
 }
 async function control(command){
  if(!session)return;return await transport.request(`/visualizations/${session.session_id}/controls`,'POST',{...command,generation:session.generation,command_id:newCommandId()},'controls');
 }
 async function onClick(event){
  const action=event.target.closest('[data-wb]')?.dataset.wb;if(!action)return;
  try{
   if(action==='tab-model'||action==='tab-policy'){setTab(action==='tab-model'?'model':'policy');return;}
   if(action==='start')await start();
   else if(action==='stop'){await stop();message('会话已停止；模型和训练日志保留。');}
   else if(action==='refresh')await readCheckpoints();
   else if(action.startsWith('camera-'))await control({action:'camera',mode:action==='camera-reset'?'reset':'follow'});
   else await control({action});
  }catch(e){if(active)message(e.message,true);}
 }
 function onKey(event){
  if(!event.target.closest('.workbench-tabs')||!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
  event.preventDefault();setTab(event.key==='Home'?'policy':event.key==='End'?'model':tab==='policy'?'model':'policy');el(tab+'-tab').focus();
 }
 function showProtocol(data){
  const p=data.protocol;commandUI?.setProtocol(p);resetUI?.setProtocol(p);disturbanceUI?.setProtocol(p);
  el('protocol').innerHTML=`<p><strong>${esc(data.task_id)}</strong></p><p class="small muted">Seed ${data.seed} · ${data.sim_seconds==null?'持续观察 · 手动停止':'仿真时长（s） '+esc(data.sim_seconds)} · ${esc(data.device)}</p>${p?`<p class="mono small">物理时间步（s） ${measured(p.physics_dt)}<br>控制时间步（s） ${measured(p.control_dt)} · decimation ${p.decimation}</p><p class="small muted">策略配置：${esc(p.policy_config.source)}${p.policy_config.registered_fallback_fields.length?'；注册配置补充 '+esc(p.policy_config.registered_fallback_fields.join(', ')):''}</p>`:''}<p class="small muted">确定性推理 · checkpoint 归一化<br>${Array.isArray(p?.disturbances)?'保留初始化 / 重置事件与噪声 · 周期干扰由面板控制<br>头部 / 躯干目标固定为零':'当前会话保留原生任务事件；未接入干扰控制'} · 关闭课程<br>${p?.ignored_episode_timeouts?.length?'忽略训练回合超时 · 真实失败后暂停':'任务终止后暂停'} · 不恢复训练阶段</p><p class="mono small model-provenance">${esc(data.checkpoint.filename)}${data.checkpoint_sha256?'<br>SHA '+esc(data.checkpoint_sha256.slice(0,16))+'…':''}</p>`;
 }
 function showFrame(frame){
  if(!active||!session||frame.session_id!==session.session_id||frame.generation<session.generation)return;
  const terminalChanged=currentFrame?.diagnostics.terminal!==frame.diagnostics.terminal;currentFrame=frame;updateFrameTracking(el('frame-tracking'),frame.diagnostics);el('frame-disturbances').innerHTML=disturbanceSummary(frame.diagnostics.disturbances);session.generation=frame.generation;el('image').hidden=false;el('placeholder').hidden=true;recordingUI?.frame();commandUI?.update(frame);resetUI?.update(frame);disturbanceUI?.update(frame);
  const now=performance.now();paintTimes.push(now);paintTimes=paintTimes.filter(t=>now-t<1500);const fps=paintTimes.length>1?(paintTimes.length-1)*1000/(now-paintTimes[0]):null;
  el('performance').textContent=[fps?'帧率（FPS）'+fps.toFixed(0):'',typeof frame.telemetry?.realtime_factor==='number'?'实时倍率 '+frame.telemetry.realtime_factor.toFixed(2):'',frame.telemetry?.render_ms!=null?'渲染（ms）'+frame.telemetry.render_ms.toFixed(0):''].filter(Boolean).join(' · ');
  el('performance').title=[['snapshot_ms','快照'],['policy_step_ms','策略控制步'],['render_ms','渲染'],['encode_ms','编码']].map(([key,label])=>label+'（ms） '+measured(frame.telemetry?.[key])).join(' · ');
  el('time').textContent=measured(frame.sim_time);el('step').textContent=String(frame.control_step);el('reward').textContent=measured(frame.diagnostics.reward);el('frame').textContent=`${frame.frame_seq} / ${frame.generation}`;
  const terms=frame.diagnostics.reward_terms,signature=terms.map(t=>t.name).join('|');
  if(el('rewards').dataset.terms!==signature){el('rewards').dataset.terms=signature;el('rewards').innerHTML=terms.length?terms.map(t=>`<div class="workbench-reward-row"><span title="权重 ${esc(t.weight)}">${esc(t.name)}</span><strong class="mono"></strong></div>`).join(''):'<p class="small muted">当前没有控制步奖励。</p>';}
  el('rewards').querySelectorAll('strong').forEach((node,i)=>node.textContent=measured(terms[i].step_contribution));
  if(el('raw').parentElement.open)showRaw(frame);if(terminalChanged)syncControls();
 }
 function showRaw(frame){
  el('raw').textContent=JSON.stringify({source:frame.diagnostics.source,episode:frame.episode,action:frame.diagnostics.action,qpos:frame.diagnostics.qpos,qvel:frame.diagnostics.qvel,ctrl:frame.diagnostics.ctrl,contact_notice:frame.diagnostics.contact_notice},null,2);
 }
 async function poll(version){
  if(!active||version!==epoch||!session)return;const sid=session.session_id,local=transport;pollController=new AbortController();
  try{
   await local.stream(sid,currentFrame?.frame_seq||0,pollController.signal,(metadata,blob)=>{
    if(!active||version!==epoch||session?.session_id!==sid)return;
    if(metadata.kind==='session'){
     session=metadata.data;message(session.message,session.status==='failed');showProtocol(session);syncControls();
     if(ended.has(session.status))return;
    }else if(metadata.kind==='frame'){
     if(metadata.session_id!==sid||metadata.generation<session.generation||metadata.frame_seq<=(currentFrame?.frame_seq||0))return;
     presenter.push(metadata,blob);
    }
   });
   if(active&&version===epoch&&session?.session_id===sid&&ended.has(session.status)){session=null;syncControls();}
  }catch(e){if(active&&version===epoch&&e.name!=='AbortError')message('画面连接正在恢复：'+e.message,true);}
  finally{if(active&&version===epoch&&session&&!ended.has(session.status))pollTimer=setTimeout(()=>void poll(version),700);}
 }
 document.addEventListener('visibilitychange',()=>{if(document.hidden&&session?.status==='running')void control({action:'pause'}).catch(()=>{});});
 window.addEventListener('pagehide',()=>unmount());
 return {mount,unmount};
}
