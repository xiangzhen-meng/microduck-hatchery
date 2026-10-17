import { esc, withUnit } from '../components/dom.js';
import { disturbanceRemote } from '../views/remote-controls.js';
import { bindControlPanels, openControlPanel } from '../components/control-panels.js';
const axes=['x','y','z','roll','pitch','yaw'];
const number=v=>typeof v==='number'&&Number.isFinite(v)?Number(v.toFixed(3)):'—';
const eventValue=event=>`${event.source==='automatic'?'周期':'手动'} · 仿真时间（s） ${number(event.sim_time)} · ${event.delta.map((v,i)=>v?`${withUnit(axes[i],i<3?'m/s':'rad/s')} ${v>0?'+':''}${number(v)}`:'').filter(Boolean).join(' / ')||'零增量'}`;

export function disturbanceSummary(rows){
 if(!rows)return '';
 return `<h3 class="frame-tracking-heading">当前干扰</h3>${rows.map(r=>`<div class="frame-command"><strong>${esc(r.name)}</strong><span class="badge readonly">${r.enabled?'周期开启':'周期关闭'}</span><span>${r.count} 次${r.pending_pulses?` · 待施加 ${r.pending_pulses} 次`:''}</span></div>`).join('')||'<p class="frame-tracking-note">当前任务无周期干扰事件。</p>'}`;
}

export function createDisturbances(host,send,onError,summaryHost=null){
 let signature='',ready=false,disposed=false,generation=null;
 const panels=bindControlPanels(host);
 const descriptors=new Map(),actual=new Map(),pending=new Map(),busy=new Set();
 const formFor=name=>Array.from(host.querySelectorAll('[data-disturbance-name]')).find(f=>f.dataset.disturbanceName===name);
 const fields=(form,key)=>Array.from(form.querySelectorAll(`[data-disturbance-${key}]`));
 const values=(form,key)=>fields(form,key).map(i=>i.value===''?NaN:Number(i.value));
 function summary(rows, fallback='等待同帧状态'){
  if(!summaryHost)return;
  const enabled=rows?.some(row=>row.enabled),queued=rows?.reduce((n,row)=>n+(row.pending_pulses||0),0)||0;
  summaryHost.textContent=Array.isArray(rows)?(rows.length?(enabled?'周期开启':'周期关闭')+(queued?' · 待施加 '+queued:''):'无周期干扰'):fallback;
  summaryHost.classList.toggle('is-active',Boolean(enabled||queued));
 }
 function refresh(form){
  const name=form.dataset.disturbanceName,row=actual.get(name),valid=ready&&!!row&&!busy.has(name),strength=values(form,'strength');
  form.querySelectorAll('button,input').forEach(b=>b.disabled=!ready||busy.has(name));
  form.querySelectorAll('button').forEach(b=>b.disabled=!valid);
  form.querySelectorAll('[data-disturbance-axis]').forEach(b=>b.disabled=!valid||!(strength[Number(b.dataset.disturbanceAxis)]>0));
  const toggle=form.querySelector('[data-disturbance-action="toggle"]');if(toggle){toggle.textContent=row?.enabled?'关闭周期':'开启周期';toggle.setAttribute('aria-pressed',String(Boolean(row?.enabled)));}
 }
 function setProtocol(protocol){
  host.hidden=!protocol||(Array.isArray(protocol.disturbances)&&!protocol.disturbances.length);
  const next=JSON.stringify([Boolean(protocol),protocol?.disturbances]);if(next===signature)return;
  panels.close();signature=next;actual.clear();pending.clear();busy.clear();descriptors.clear();generation=null;
  summary(Array.isArray(protocol?.disturbances)&&!protocol.disturbances.length?[]:null);
  if(!protocol){host.innerHTML='';return;}
  if(!Array.isArray(protocol.disturbances)){host.innerHTML='<p class="inline-alert">此会话未提供干扰调节，请重新加载策略。</p>';return;}
  for(const d of protocol.disturbances)descriptors.set(d.name,d);
  host.innerHTML=disturbanceRemote(protocol.disturbances);setReady(ready);
 }
 function setReady(value){ready=value;if(!ready)panels.close();host.querySelectorAll('button,input').forEach(e=>e.disabled=!ready);host.querySelectorAll('[data-disturbance-name]').forEach(form=>{if(descriptors.get(form.dataset.disturbanceName)?.supported)refresh(form);});}
 function validate(form){
  const invalid=Array.from(form.querySelectorAll('input')).find(i=>!i.checkValidity());
  if(invalid){openControlPanel(form.querySelector('[data-control-panel]'),form.querySelector('[data-control-toggle]'));invalid.reportValidity();return false;}
  const interval=values(form,'interval');if(interval[0]>interval[1]){openControlPanel(form.querySelector('[data-control-panel]'),form.querySelector('[data-control-toggle]'));form.querySelector('[data-disturbance-feedback]').textContent='最短间隔不能大于最长间隔';return false;}
  return true;
 }
 async function apply(form,command){
  const name=form.dataset.disturbanceName;if(!ready||busy.has(name)||disposed||!validate(form))return;
  const sentGeneration=generation;busy.add(name);refresh(form);form.querySelector('[data-disturbance-feedback]').textContent='正在下发…';
  try{const result=await send({action:'disturbance',name,...command});if(disposed||!result||!form.isConnected||generation!==sentGeneration)return;pending.set(name,result.command_id);form.querySelector('[data-disturbance-feedback]').textContent=command.mode==='pulse'?'已排队 · 待控制步':'等待同帧确认…';confirm(form);}
  catch(e){if(!disposed&&form.isConnected){form.querySelector('[data-disturbance-feedback]').textContent=e.message;onError(e);}}
  finally{busy.delete(name);if(!disposed&&form.isConnected)refresh(form);}
 }
 function configure(form,enabled){return {mode:'configure',enabled,strength:values(form,'strength'),interval_s:values(form,'interval')};}
 function click(event){
  const b=event.target.closest('[data-disturbance-action],[data-disturbance-axis]');if(!b||b.disabled)return;
  const form=b.closest('[data-disturbance-name]'),name=form.dataset.disturbanceName,d=descriptors.get(name),strength=values(form,'strength');
  if(b.dataset.disturbanceAxis!==undefined){const vector=d.fields.map(()=>0),i=Number(b.dataset.disturbanceAxis);vector[i]=strength[i]*Number(b.dataset.disturbanceSign);void apply(form,{mode:'pulse',values:vector});}
  else if(b.dataset.disturbanceAction==='random')void apply(form,{mode:'pulse',values:strength,random:true});
  else if(b.dataset.disturbanceAction==='toggle')void apply(form,configure(form,!actual.get(name)?.enabled));
  else {fields(form,'strength').forEach((input,i)=>input.value=d.original_strength[i]);fields(form,'interval').forEach((input,i)=>input.value=d.original_interval_s[i]);void apply(form,configure(form,Boolean(actual.get(name)?.enabled)));}
 }
 function confirm(form){
  const name=form.dataset.disturbanceName,row=actual.get(name);
  if(pending.has(name)&&pending.get(name)===row?.applied_command_id){form.querySelector('[data-disturbance-feedback]').textContent=row.last?.command_id===pending.get(name)?'已施加 · 步 '+row.last.control_step:'设置已应用';pending.delete(name);}
 }
 function update(frame){
  summary(frame.diagnostics.disturbances);
  if(generation!==null&&generation!==frame.generation){pending.clear();actual.clear();host.querySelectorAll('[data-disturbance-feedback]').forEach(e=>e.textContent='已重置 · 计数归零');}generation=frame.generation;
  for(const row of frame.diagnostics.disturbances||[]){
   const first=!actual.has(row.name);actual.set(row.name,row);const form=formFor(row.name);if(!form)continue;
   form.querySelector('[data-disturbance-status]').textContent=row.enabled?'周期开启':'周期关闭';
   if(!descriptors.get(row.name)?.supported)continue;
   if(first){fields(form,'strength').forEach((input,i)=>input.value=row.strength[i]);fields(form,'interval').forEach((input,i)=>input.value=row.interval_s[i]);}
   const current=form.querySelector('[data-disturbance-current]');
   current.textContent=`${row.count} 次${row.pending_pulses?' · 待 '+row.pending_pulses:''}`;
   current.title=`本回合 ${row.count} 次${row.enabled?' · 下次间隔（s）约 '+number(row.next_in_s):''}${row.pending_pulses?' · 待施加 '+row.pending_pulses+' 次':''}${row.last?' · 最近 '+eventValue(row.last):' · 尚未施加干扰'}`;
   form.querySelector('[data-disturbance-history]').innerHTML=(row.recent||[]).slice().reverse().map(e=>`<li>${esc(eventValue(e))} · 控制步 ${e.control_step}</li>`).join('');
   confirm(form);refresh(form);
  }
 }
 function input(event){const form=event.target.closest('[data-disturbance-name]');if(form)refresh(form);}
 function submit(event){if(event.target.matches('[data-disturbance-name]')){event.preventDefault();void apply(event.target,configure(event.target,Boolean(actual.get(event.target.dataset.disturbanceName)?.enabled)));}}
 host.addEventListener('click',click);host.addEventListener('input',input);host.addEventListener('submit',submit);
 return {setProtocol,setReady,update,destroy(){disposed=true;panels.destroy();setReady(false);host.removeEventListener('click',click);host.removeEventListener('input',input);host.removeEventListener('submit',submit);}};
}
