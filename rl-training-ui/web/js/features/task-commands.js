import { commandPresets } from './command-presets.js';
import { commandRemote } from '../views/remote-controls.js';
import { bindControlPanels, openControlPanel } from '../components/control-panels.js';
import { withUnit } from '../components/dom.js';
const compact = value => Number(Number(value).toPrecision(4));
export function createTaskCommands(host,send,onError){
 let signature='',pending=new Map(),ready=false,disposed=false,inFlight=false,currentFrame=null;const timers=new Map(),queued=new Map(),descriptors=new Map();
 const panels=bindControlPanels(host);
 const values = form => Array.from(form.querySelectorAll('[data-command-field]')).map(e=>Number(e.value));
 function presets(form){
  const speeds=Object.fromEntries(Array.from(form.querySelectorAll('[data-command-speed]')).map(e=>[e.dataset.commandSpeed,e.value===''?NaN:Number(e.value)]));
  return commandPresets(descriptors.get(form.dataset.commandName),speeds);
 }
 function refresh(form){
  const command=descriptors.get(form.dataset.commandName);
  const actual=currentFrame?.diagnostics.commands?.find(c=>c.name===command.name);
  for(const preset of presets(form)){
   const button=form.querySelector(`[data-command-preset="${preset.id}"]`);
   button.disabled=!ready||!preset.enabled;
   button.title=preset.enabled?command.fields.map((f,i)=>`${withUnit(f.label,f.unit)} ${compact(preset.values[i])}`).join(' · '):'设置有效的快捷速度';
   button.setAttribute('aria-pressed',String(Boolean(actual?.held&&preset.enabled&&preset.values.every((v,i)=>Math.abs(v-actual.values[i])<1e-6))));
  }
  const stop=form.querySelector('[data-command-action="zero"]');
  stop?.setAttribute('aria-pressed',String(Boolean(actual?.held&&actual.values.every(v=>Math.abs(v)<1e-6))));
 }
 function setProtocol(protocol){
  const data=(protocol?.commands||[]).filter(c=>!['head_pose','body_pose'].includes(c.name)&&!(c.kind==='velocity'&&c.fields.length&&c.fields.every(f=>f.range[0]===0&&f.range[1]===0)));
  host.hidden=!data.length;
  const next=JSON.stringify(data);if(next===signature)return;
  panels.close();signature=next;pending.clear();queued.clear();currentFrame=null;descriptors.clear();
  for(const timer of timers.values())clearTimeout(timer);timers.clear();
  for(const command of data)descriptors.set(command.name,command);
  host.innerHTML=commandRemote(data);setReady(ready);
 }
 function setReady(value){ready=value;if(!ready){panels.close();for(const t of timers.values())clearTimeout(t);timers.clear();queued.clear();pending.clear();}host.querySelectorAll('button,input,select').forEach(e=>e.disabled=!ready||(e.type==='range'&&e.min===e.max));host.querySelectorAll('[data-command-name]').forEach(form=>{if(descriptors.get(form.dataset.commandName).supported)refresh(form);});}
 function apply(form,mode='hold'){
  if(!ready||disposed)return;
  const name=form.dataset.commandName;clearTimeout(timers.get(name));timers.delete(name);
  if(mode==='hold'){const invalid=Array.from(form.querySelectorAll('[data-command-field]')).find(input=>!input.checkValidity());if(invalid){openControlPanel(form.querySelector('[data-control-panel]'),form.querySelector('[data-control-toggle]'));invalid.reportValidity();return;}}
  queued.set(name,{form,action:'task_command',name,mode,values:values(form)});form.querySelector('[data-command-feedback]').textContent='正在下发…';void flush();
 }
 async function flush(){
  if(inFlight||!ready||disposed||!queued.size)return;
  const [name,item]=queued.entries().next().value;queued.delete(name);inFlight=true;
  try{
   const {form,...command}=item,result=await send(command);
   if(disposed||!ready||!form.isConnected||!result)return;
   pending.set(name,result.command_id);form.querySelector('[data-command-feedback]').textContent='等待同帧确认…';if(currentFrame)update(currentFrame);
  }catch(e){if(!disposed){if(item.form.isConnected)item.form.querySelector('[data-command-feedback]').textContent=e.message;onError(e);}}
  finally{inFlight=false;if(ready&&!disposed&&queued.size)void flush();}
 }
 function input(event){
  const target=event.target,form=target.closest('[data-command-name]');if(!form||!descriptors.get(form.dataset.commandName)?.supported)return;
  if(target.dataset.commandSlider!==undefined)form.querySelector(`[data-command-field="${target.dataset.commandSlider}"]`).value=target.value;
  else if(target.dataset.commandField!==undefined){const slider=form.querySelector(`[data-command-slider="${target.dataset.commandField}"]`);if(slider)slider.value=target.value;}
  refresh(form);
  if(target.dataset.commandSpeed!==undefined)return;
  if(form.querySelector('[data-command-live]')?.checked){const name=form.dataset.commandName;clearTimeout(timers.get(name));timers.set(name,setTimeout(()=>apply(form),80));}
 }
 function submit(e){if(e.target.matches('[data-command-name]')){e.preventDefault();void apply(e.target);}}
 function setValues(form,target){
  form.querySelectorAll('[data-command-field]').forEach((input,i)=>{input.value=target[i];const slider=form.querySelector(`[data-command-slider="${i}"]`);if(slider)slider.value=target[i];});refresh(form);
 }
 function click(e){
  const button=e.target.closest('[data-command-action],[data-command-preset]');if(!button||button.disabled)return;const form=button.closest('[data-command-name]');
  if(button.dataset.commandPreset!==undefined){const preset=presets(form).find(p=>p.id===button.dataset.commandPreset);if(!preset?.enabled)return;setValues(form,preset.values);void apply(form);}
  else if(button.dataset.commandAction==='zero'){setValues(form,values(form).map(()=>0));void apply(form);}
  else void apply(form,'release');
 }
 function update(frame){
  currentFrame=frame;
  for(const c of frame.diagnostics.commands||[]){
   const form=Array.from(host.querySelectorAll('[data-command-name]')).find(f=>f.dataset.commandName===c.name);if(!form)continue;
   form.querySelector('[data-command-mode]').textContent=c.held?'手动保持':'任务采样';
   form.querySelector('[data-command-current]').textContent='实际 command：'+c.values.map(compact).join(' / ');
   if(descriptors.get(c.name).supported)refresh(form);
   if(pending.has(c.name)&&pending.get(c.name)===(c.applied_command_id||frame.last_command_id)){form.querySelector('[data-command-feedback]').textContent=`已应用 · 控制步 ${frame.control_step}`;pending.delete(c.name);}
  }
 }
 host.addEventListener('input',input);host.addEventListener('change',input);host.addEventListener('submit',submit);host.addEventListener('click',click);
 return {setProtocol,setReady,update,destroy(){disposed=true;panels.destroy();setReady(false);host.removeEventListener('input',input);host.removeEventListener('change',input);host.removeEventListener('submit',submit);host.removeEventListener('click',click);}};
}
