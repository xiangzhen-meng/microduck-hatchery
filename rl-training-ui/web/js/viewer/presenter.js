// Decode only the newest pending image. Canvas displays pixels, never 3D geometry.
export function createPresenter(canvas,onPaint,onError,canPaint=()=>true){
 let latest=null,busy=false,disposed=false,epoch=0;
 async function drain(){
  if(busy||disposed)return;busy=true;
  try{
   while(latest&&!disposed){
    const packet=latest;latest=null;const bitmap=await createImageBitmap(packet.blob);
    if(disposed){bitmap.close();break;}if(packet.epoch!==epoch||!canPaint(packet.metadata)){bitmap.close();continue;}
    if(latest&&latest.metadata.frame_seq>packet.metadata.frame_seq){bitmap.close();continue;}
    if(canvas.width!==bitmap.width||canvas.height!==bitmap.height){canvas.width=bitmap.width;canvas.height=bitmap.height;}
    canvas.getContext('2d',{alpha:false}).drawImage(bitmap,0,0);bitmap.close();onPaint(packet.metadata);
   }
  }catch(e){if(!disposed)onError(e);}
  finally{busy=false;if(latest&&!disposed)void drain();}
 }
 return {push(metadata,blob){latest={metadata,blob,epoch};void drain();},clear(){epoch++;latest=null;canvas.hidden=true;},dispose(){epoch++;disposed=true;latest=null;}};
}
