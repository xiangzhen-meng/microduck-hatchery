/** Camera input only; backend owns camera rendering and physics. */
export function bindCamera(viewport, send) {
 let pointer=null,timer=null,inFlight=false,disposed=false;const pending=new Map();
 function schedule(mode,dx,dy){
  const value=pending.get(mode)||{action:'camera',mode,dx:0,dy:0};
  value.dx=Math.max(-500,Math.min(500,value.dx+dx));value.dy=Math.max(-500,Math.min(500,value.dy+dy));pending.set(mode,value);
  if(!timer&&!inFlight)timer=setTimeout(()=>{timer=null;void flush();},16);
 }
 async function flush(){
  if(disposed||inFlight||!pending.size)return;
  const [mode,command]=pending.entries().next().value;pending.delete(mode);inFlight=true;
  try{await send(command);}finally{inFlight=false;if(!disposed&&pending.size)timer=setTimeout(()=>{timer=null;void flush();},16);}
 }
 function down(e){if(![0,2].includes(e.button))return;e.preventDefault();viewport.focus();pointer={id:e.pointerId,x:e.clientX,y:e.clientY,pan:e.button===2||e.shiftKey};viewport.setPointerCapture(e.pointerId);}
 function move(e){if(!pointer||pointer.id!==e.pointerId)return;schedule(pointer.pan?'pan':'orbit',e.clientX-pointer.x,e.clientY-pointer.y);pointer.x=e.clientX;pointer.y=e.clientY;}
 function up(){if(pointer&&viewport.hasPointerCapture(pointer.id))viewport.releasePointerCapture(pointer.id);pointer=null;}
 function wheel(e){e.preventDefault();schedule('zoom',0,e.deltaY);}
 function context(e){e.preventDefault();}
 const listeners=[['pointerdown',down],['pointermove',move],['pointerup',up],['pointercancel',up],['wheel',wheel],['contextmenu',context]];
 for(const [event,handler]of listeners)viewport.addEventListener(event,handler,event==='wheel'?{passive:false}:undefined);
 return ()=>{disposed=true;clearTimeout(timer);pending.clear();up();for(const [event,handler]of listeners)viewport.removeEventListener(event,handler);};
}
