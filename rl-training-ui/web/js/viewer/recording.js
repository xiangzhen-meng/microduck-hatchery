// Encode received pixels only. No policy calls, physics steps or extra backend renders.
import { finalizeWebM } from './webm-finalizer.js';
const candidates = [
 {id:'webm', label:'WebM', mime:'video/webm;codecs=vp8', extension:'webm'},
 {id:'mp4', label:'MP4', mime:'video/mp4', extension:'mp4'}
];
export function recordingFormats() {
 if (!globalThis.MediaRecorder || !HTMLCanvasElement.prototype.captureStream) return [];
 return candidates.filter(f => MediaRecorder.isTypeSupported(f.mime));
}
function timestamp() {
 const parts = Object.fromEntries(new Intl.DateTimeFormat('en-CA', {timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).formatToParts(new Date()).map(p => [p.type,p.value]));
 return parts.year+parts.month+parts.day+'-'+parts.hour+parts.minute+parts.second;
}
const safeName = value => String(value || 'policy').replace(/[\\/:*?"<>|\u0000-\u001f]/g,'-').slice(0,100);

export function createVideoRecorder({maxBytes=128*1024*1024}={}) {
 let run=null,pendingImport=null,serial=0,error='';
 const clips=[],listeners=new Set();
 const elapsed = item => item.elapsedMs+(item.paused||item.stopping?0:performance.now()-item.phaseStart);
 const storedBytes = () => clips.reduce((n,c)=>n+c.size,0);
 function snapshot() {
  return {status:pendingImport?'stopping':run?(run.stopping?'stopping':run.paused?'paused':'recording'):'idle',elapsedMs:run?elapsed(run):0,sessionId:run?.sessionId,mode:run?.mode,error,clips:clips.slice()};
 }
 function emit() { const state=snapshot();for(const listener of listeners)listener(state); }
 function release(item) { item.stream.getTracks().forEach(track=>track.stop());item.chunks.length=0;item.source=null;item.context=null;item.canvas.width=1;item.canvas.height=1; }
 function addClip(blob,name,metadata) {
  const clip={id:String(++serial),name,url:URL.createObjectURL(blob),size:blob.size,type:blob.type,...metadata};
  clips.push(clip);return clip;
 }
 async function finish(item) {
  if (run!==item) return;
  let clip=null;
  const blob=new Blob(item.chunks,{type:item.recorder.mimeType||item.format.mime});
  if(!item.stopping){item.elapsedMs=elapsed(item);item.stopping=true;emit();}
  if(blob.size){
   let result={blob,durationMs:elapsed(item),width:item.width,height:item.height},seekable=null;
   if(item.format.id==='webm'){
    try{result=await finalizeWebM(blob);seekable=true;}
    catch(e){error='视频定位索引生成失败：'+e.message+' 已保留原始片段。';seekable=false;}
   }
   clip=addClip(result.blob,item.name,{elapsedMs:result.durationMs,width:result.width,height:result.height,seekable});
  }else error=error||'没有生成视频画面，请录制一段画面后重试。';
  release(item);run=null;emit();item.resolve(clip);
 }
 function copy(item,force=false) {
  if(item.stopping||item.paused||item.recorder.state!=='recording')return;
  const now=performance.now();if(!force&&now-item.lastPaint<1000/30)return;
  // Fixed encoding size also survives a backend frame size change.
  item.context.drawImage(item.source,0,0,item.width,item.height);item.track.requestFrame?.();item.lastPaint=now;
 }
 function stop() {
  if(pendingImport)return pendingImport.done;
  const item=run;if(!item)return Promise.resolve(null);if(item.stopping)return item.done;
  copy(item,true);item.elapsedMs=elapsed(item);item.stopping=true;
  if(item.recorder.state!=='inactive')item.recorder.stop();
  emit();return item.done;
 }
 function start(source,metadata={},options={}) {
  if(run||pendingImport)throw Error('上一段视频正在录制或导出。');
  const formats=recordingFormats(),format=formats.find(f=>f.id===options.format)||formats[0];
  if(!format)throw Error('当前浏览器未开放画面录制功能。');
  if(storedBytes()>=maxBytes)throw Error('请先下载并移除菜单中的已有片段，再开始录制。');
  const canvas=document.createElement('canvas');canvas.width=source.width;canvas.height=source.height;
  const context=canvas.getContext('2d',{alpha:false});context.drawImage(source,0,0);
  const stream=canvas.captureStream(30),track=stream.getVideoTracks()[0];
  let recorder;
  try{recorder=new MediaRecorder(stream,{mimeType:format.mime,videoBitsPerSecond:2500000});}
  catch(e){stream.getTracks().forEach(t=>t.stop());throw e;}
  const item={id:++serial,canvas,context,source,stream,track,recorder,format,sessionId:metadata.sessionId,mode:options.mode||'manual',chunks:[],bytes:0,elapsedMs:0,phaseStart:performance.now(),lastPaint:-Infinity,paused:false,stopping:false,width:canvas.width,height:canvas.height};
  item.name=safeName(metadata.taskId)+'_'+safeName(metadata.checkpoint||'checkpoint').replace(/\.pt$/i,'')+'_'+timestamp()+'-'+item.id+'.'+format.extension;
  item.done=new Promise(resolve=>item.resolve=resolve);run=item;error='';
  recorder.addEventListener('dataavailable',e=>{
   if(e.data.size){item.chunks.push(e.data);item.bytes+=e.data.size;}
   if(run===item&&!item.stopping&&storedBytes()+item.bytes>=maxBytes){error='片段缓存已满，录制已结束。请下载并移除已有片段。';void stop();}
  });
  recorder.addEventListener('stop',()=>{void finish(item);});
  recorder.addEventListener('error',e=>{error='视频编码失败：'+(e.error?.message||'浏览器编码器异常');void stop();});
  // Reconcile a fast pause/resume pair even when native events are still queued.
  recorder.addEventListener('pause',()=>{if(run===item&&!item.stopping&&!item.paused)recorder.resume();});
  recorder.addEventListener('resume',()=>{if(run===item&&!item.stopping){if(item.paused)recorder.pause();else copy(item,true);}});
  try{recorder.start(1000);copy(item,true);emit();}
  catch(e){release(item);run=null;item.resolve(null);throw e;}
  return snapshot();
 }
 function pause() {
  if(!run||run.stopping||run.paused)return;
  run.elapsedMs=elapsed(run);run.paused=true;
  if(run.recorder.state==='recording')run.recorder.pause();emit();
 }
 function resume() {
  if(!run||run.stopping||!run.paused)return;
  run.paused=false;run.phaseStart=performance.now();
  if(run.recorder.state==='paused')run.recorder.resume();else copy(run,true);emit();
 }
 async function importWebM(file) {
  if(run||pendingImport)throw Error('请先结束当前录制或导出。');
  if(!file.size)throw Error('所选视频是空文件。');
  if(storedBytes()+file.size>maxBytes)throw Error('视频超过剩余缓存容量，请先移除页面中的片段。');
  const item={};item.done=new Promise(resolve=>item.resolve=resolve);pendingImport=item;error='';emit();
  try{
   const result=await finalizeWebM(file);
   const clip=addClip(result.blob,safeName(file.name.replace(/\.webm$/i,''))+'_seekable.webm',{elapsedMs:result.durationMs,width:result.width,height:result.height,seekable:true});
   return clip;
  }catch(e){error='视频修复失败：'+e.message;throw e;}
  finally{pendingImport=null;emit();item.resolve();}
 }
 return {start,stop,pause,resume,importWebM,state:snapshot,capture(){if(run)copy(run);},
  subscribe(listener){listeners.add(listener);listener(snapshot());return()=>listeners.delete(listener);},
  remove(id){const index=clips.findIndex(c=>c.id===id);if(index<0)return;URL.revokeObjectURL(clips[index].url);clips.splice(index,1);error='';emit();},
  async dispose(){await stop();clips.forEach(c=>URL.revokeObjectURL(c.url));clips.length=0;listeners.clear();}
 };
}
