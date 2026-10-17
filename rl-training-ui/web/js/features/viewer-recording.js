import { esc } from '../components/dom.js';
import { positionControlPanel } from '../components/control-panels.js';
import { recordingFormats } from '../viewer/recording.js';
import { recordedClips, recordingTime } from '../views/recording.js';

export function createViewerRecording(host,canvas,recorder,preferences,context,onError) {
 const formats=recordingFormats(),toggle=host.querySelector('[data-record-action="toggle"]'),label=host.querySelector('[data-record-label]'),menuToggle=host.querySelector('[data-record-action="menu"]'),menu=host.querySelector('[popover]'),auto=host.querySelector('[data-record-auto]'),latest=host.querySelector('[data-record-latest]'),clipList=host.querySelector('[data-record-clips]'),repair=host.querySelector('[data-record-action="repair"]'),fileInput=host.querySelector('[data-record-file]');
 let disposed=false,clipsSignature='',statusSignature='',lastError='',timer=null;
 const autoStarted=new Set();
 if(!formats.some(f=>f.id===preferences.format))preferences.format=formats[0]?.id;
 auto.checked=Boolean(preferences.auto);auto.disabled=!formats.length;
 host.querySelector('[data-record-formats]').innerHTML=formats.map(f=>`<label><input type="radio" name="video-format" value="${esc(f.id)}" data-record-format ${preferences.format===f.id?'checked':''}>${esc(f.label)}</label>`).join('')||'<span>当前浏览器未开放画面录制功能。</span>';
 function render(state=recorder.state()) {
  if(disposed)return;
  const active=['recording','paused'].includes(state.status),busy=state.status==='stopping',data=context();
  const ready=data.session&&['paused','running'].includes(data.session.status)&&data.frame?.session_id===data.session.session_id&&!canvas.hidden;
  toggle.disabled=busy||(!active&&(!formats.length||!ready));
  host.classList.toggle('is-recording',active);host.classList.toggle('is-paused',state.status==='paused');
  label.textContent=active?recordingTime(state.elapsedMs):busy?'导出中…':preferences.auto?'自动录制':'录制';
  toggle.title=active?'点击终止录制'+(state.status==='paused'?' · 测试已暂停，录制计时暂停':''):busy?'正在生成视频':ready?'开始录制观察窗口':'加载策略并收到画面后可录制';
  toggle.setAttribute('aria-label',active?'终止录制，当前时长 '+recordingTime(state.elapsedMs):'开始录制观察窗口');toggle.setAttribute('aria-pressed',String(active));
  auto.disabled=!formats.length||active||busy;
  repair.disabled=active||busy;
  host.querySelectorAll('[data-record-format]').forEach(e=>e.disabled=active||busy);
  const clip=state.clips.at(-1);latest.hidden=!clip;
  if(clip){latest.href=clip.url;latest.download=clip.name;latest.title='下载 '+clip.name;}
  else{latest.removeAttribute('href');latest.removeAttribute('download');}
  const signature=state.clips.map(c=>c.id).join('|');
  if(signature!==clipsSignature){clipsSignature=signature;clipList.innerHTML=recordedClips(state.clips);if(menu.matches(':popover-open'))position();}
  host.querySelector('[data-record-error]').textContent=state.error||lastError;
  const status=state.status+'|'+state.clips.length;
  if(status!==statusSignature){statusSignature=status;host.querySelector('[data-record-status]').textContent=active?(state.status==='paused'?'自动录制已暂停':'已开始录制'):busy?'正在导出视频':clip?'视频已生成，可下载':'尚未录制';}
  if(active&&!timer)timer=setInterval(()=>render(),500);
  else if(!active&&timer){clearInterval(timer);timer=null;}
 }
 function closeMenu(){if(menu.matches(':popover-open'))menu.hidePopover();menuToggle.setAttribute('aria-expanded','false');}
 function position(){positionControlPanel(menu,menuToggle);}
 function start(mode){
  const data=context();if(!data.session||!data.frame||canvas.hidden)return;
  lastError='';recorder.start(canvas,{sessionId:data.session.session_id,taskId:data.taskId,checkpoint:data.checkpoint},{format:preferences.format,mode});
 }
 function sync() {
  if(disposed)return;
  const data=context(),state=recorder.state(),session=data.session;
  if(state.sessionId&&(!session||session.session_id!==state.sessionId||['finished','failed','stopped'].includes(session.status)))void recorder.stop();
  else if(state.mode==='auto'&&state.status!=='stopping'){
   if(session?.status==='running')recorder.resume();else if(session?.status==='paused')recorder.pause();
  }
  if(preferences.auto&&session?.status==='running'&&data.frame?.session_id===session.session_id&&!canvas.hidden&&!autoStarted.has(session.session_id)&&recorder.state().status==='idle'){
   autoStarted.add(session.session_id);
   try{start('auto');}catch(e){lastError=e.message;onError(e);}
  }
  render();
 }
 function click(event){
  const button=event.target.closest('[data-record-action]');
  if(button&&!button.disabled){
   const action=button.dataset.recordAction;
   if(action==='menu'){
    if(menu.matches(':popover-open'))closeMenu();else{menu.showPopover();position();menuToggle.setAttribute('aria-expanded','true');auto.focus({preventScroll:true});}
   }else if(action==='close'){closeMenu();menuToggle.focus({preventScroll:true});}
   else if(action==='repair'){fileInput.click();}
   else if(action==='toggle'){
    const state=recorder.state(),data=context();if(data.session)autoStarted.add(data.session.session_id);
    try{if(['recording','paused'].includes(state.status))void recorder.stop();else start('manual');}catch(e){lastError=e.message;onError(e);render();}
   }
  }
  const remove=event.target.closest('[data-record-remove]');if(remove)recorder.remove(remove.dataset.recordRemove);
 }
 function change(event){
  if(event.target===auto){preferences.auto=auto.checked;sync();}
  else if(event.target.matches('[data-record-format]'))preferences.format=event.target.value;
  else if(event.target===fileInput){
   const file=fileInput.files[0];fileInput.value='';if(!file)return;
   lastError='';void recorder.importWebM(file).catch(e=>{lastError=e.message;onError(e);render();});
  }
 }
 function onToggle(event){if(event.target===menu)menuToggle.setAttribute('aria-expanded',String(event.newState==='open'));}
 function reposition(){if(!disposed&&menu.matches(':popover-open'))position();}
 host.addEventListener('click',click);host.addEventListener('change',change);host.addEventListener('toggle',onToggle,true);
 window.addEventListener('resize',reposition);window.addEventListener('scroll',reposition,true);
 const unsubscribe=recorder.subscribe(render);
 return {sync,frame(){
   try{sync();recorder.capture();}
   catch(e){lastError='视频录制失败：'+e.message;onError(e);void recorder.stop();render();}
  },
  stop(){return recorder.stop();},
  destroy(){if(disposed)return;closeMenu();disposed=true;clearInterval(timer);unsubscribe();void recorder.stop();host.removeEventListener('click',click);host.removeEventListener('change',change);host.removeEventListener('toggle',onToggle,true);window.removeEventListener('resize',reposition);window.removeEventListener('scroll',reposition,true);}
 };
}
