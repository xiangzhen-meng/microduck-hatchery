// Turn MediaRecorder's streaming WebM into a finite, indexed file. Encoded
// blocks are copied verbatim; timestamps come from the media, not a UI clock.
const ID = {
 segment:0x18538067, info:0x1549a966, tracks:0x1654ae6b, cluster:0x1f43b675,
 seekHead:0x114d9b74, cues:0x1c53bb6b, crc:0xbf, duration:0x4489,
 scale:0x2ad7b1, timestamp:0xe7, simpleBlock:0xa3, blockGroup:0xa0, block:0xa1
};
const segmentLevel = new Set([ID.info,ID.tracks,ID.cluster,ID.seekHead,ID.cues,0x1254c367,0x1043a770,0x1941a469]);

function vint(bytes,offset,limit,identifier=false) {
 if(offset>=limit)throw Error('WebM 元素不完整。');
 let length=1;
 while(length<=8&&!(bytes[offset]&(1<<(8-length))))length++;
 if(length>8||offset+length>limit||(identifier&&length>4))throw Error('WebM 元素头无效。');
 let value=BigInt(identifier?bytes[offset]:bytes[offset]&((1<<(8-length))-1));
 for(let i=1;i<length;i++)value=(value<<8n)|BigInt(bytes[offset+i]);
 const unknown=!identifier&&value===(1n<<BigInt(7*length))-1n;
 if(!unknown&&value>BigInt(Number.MAX_SAFE_INTEGER))throw Error('WebM 元素超出支持范围。');
 return {value:unknown?null:Number(value),length};
}
function element(bytes,start,limit) {
 const id=vint(bytes,start,limit,true),size=vint(bytes,start+id.length,limit);
 const data=start+id.length+size.length,end=size.value===null?limit:data+size.value;
 if(end>limit)throw Error('WebM 元素长度与文件不一致。');
 return {id:id.value,start,data,end,unknown:size.value===null};
}
function children(bytes,parent) {
 const result=[];
 for(let p=parent.data;p<parent.end;){
  const child=element(bytes,p,parent.end);
  if(child.unknown)throw Error('WebM 内部元素缺少长度。');
  result.push(child);p=child.end;
 }
 return result;
}
function unsigned(bytes,item) {
 if(!item)return null;
 let value=0n;
 for(let p=item.data;p<item.end;p++)value=(value<<8n)|BigInt(bytes[p]);
 if(value>BigInt(Number.MAX_SAFE_INTEGER))throw Error('WebM 数值超出支持范围。');
 return Number(value);
}
function floating(bytes,item) {
 if(!item)return null;
 const view=new DataView(bytes.buffer,bytes.byteOffset+item.data,item.end-item.data);
 return view.byteLength===8?view.getFloat64(0):view.byteLength===4?view.getFloat32(0):null;
}
function encodedUnsigned(value,width=0) {
 if(!Number.isSafeInteger(value)||value<0)throw Error('WebM 索引数值无效。');
 let v=BigInt(value);
 if(!width){width=1;while(v>=(1n<<BigInt(8*width)))width++;}
 const bytes=new Uint8Array(width);
 for(let i=width-1;i>=0;i--){bytes[i]=Number(v&255n);v>>=8n;}
 return bytes;
}
function encodedSize(value) {
 for(let width=1;width<=8;width++){
  if(BigInt(value)<(1n<<BigInt(width*7))-1n){
   const bytes=encodedUnsigned(value,width);bytes[0]|=1<<(8-width);return bytes;
  }
 }
 throw Error('WebM 文件过大。');
}
const byteSize = part => part.size??part.byteLength;
function packed(id,parts) {
 return new Blob([encodedUnsigned(id),encodedSize(parts.reduce((sum,p)=>sum+byteSize(p),0)),...parts]);
}
const uintElement = (id,value,width=0) => packed(id,[encodedUnsigned(value,width)]);
function seekHead(positions) {
 return packed(ID.seekHead,[ID.info,ID.tracks,ID.cues].map(id=>packed(0x4dbb,[
  packed(0x53ab,[encodedUnsigned(id)]),uintElement(0x53ac,positions[id]||0,8)
 ])));
}

export async function finalizeWebM(source) {
 const bytes=new Uint8Array(await source.arrayBuffer());
 let segment=null;
 for(let p=0;p<bytes.length;){
  const item=element(bytes,p,bytes.length);
  if(item.id===ID.segment){segment=item;break;}
  if(item.unknown)throw Error('WebM 文件头不完整。');
  p=item.end;
 }
 if(!segment)throw Error('没有找到 WebM 视频数据。');
 const clusters=[],metadata=[];
 let info=null,tracks=null;
 for(let p=segment.data;p<segment.end;){
  const item=element(bytes,p,segment.end);
  if(item.id===ID.cluster){
   const parts=[];
   let q=item.data;
   while(q<item.end){
    const child=element(bytes,q,item.end);
    // Unknown-size clusters end at the next segment-level sibling. Element
    // sizes skip compressed payloads; never search for magic bytes in frames.
    if(item.unknown&&segmentLevel.has(child.id))break;
    if(child.unknown)throw Error('WebM Cluster 内部元素不完整。');
    parts.push(child);q=child.end;
   }
   clusters.push({parts});p=item.unknown?q:item.end;
  }else{
   if(item.unknown)throw Error('WebM 元数据缺少长度。');
   if(item.id===ID.info)info=item;
   else if(item.id===ID.tracks)tracks=item;
   else if(![ID.seekHead,ID.cues,ID.crc].includes(item.id))metadata.push(source.slice(item.start,item.end));
   p=item.end;
  }
 }
 if(!info||!tracks||!clusters.length)throw Error('WebM 缺少视频轨道或画面。');
 const infoParts=children(bytes,info);
 const scale=unsigned(bytes,infoParts.find(e=>e.id===ID.scale))??1000000;
 if(!scale)throw Error('WebM 时间刻度无效。');
 const video=children(bytes,tracks).filter(e=>e.id===0xae).map(entry=>children(bytes,entry)).find(parts=>unsigned(bytes,parts.find(e=>e.id===0x83))===1);
 if(!video)throw Error('文件没有视频轨道。');
 const track=unsigned(bytes,video.find(e=>e.id===0xd7));
 const defaultDuration=unsigned(bytes,video.find(e=>e.id===0x23e383));
 const videoConfig=video.find(e=>e.id===0xe0);
 const dimensions=videoConfig?children(bytes,videoConfig):[];
 const width=unsigned(bytes,dimensions.find(e=>e.id===0xb0)),height=unsigned(bytes,dimensions.find(e=>e.id===0xba));
 const points=[];
 let latest=-Infinity,latestFrameDuration=null,previous=null,lastInterval=null,frameCount=0;
 for(let index=0;index<clusters.length;index++){
  const cluster=clusters[index];
  const timestamp=unsigned(bytes,cluster.parts.find(e=>e.id===ID.timestamp))??0;
  let blockNumber=0;
  for(const item of cluster.parts){
   let block=null,keyframe=false,blockDuration=null;
   if(item.id===ID.simpleBlock){block=item;}
   else if(item.id===ID.blockGroup){
    const parts=children(bytes,item);block=parts.find(e=>e.id===ID.block);
    keyframe=!parts.some(e=>e.id===0xfb);blockDuration=unsigned(bytes,parts.find(e=>e.id===0x9b));
   }else continue;
   blockNumber++;
   if(!block)continue;
   const number=vint(bytes,block.data,block.end),p=block.data+number.length;
   if(p+3>block.end||number.value===null)throw Error('WebM 视频块不完整。');
   if(number.value!==track)continue;
   const relative=new DataView(bytes.buffer,bytes.byteOffset+p,2).getInt16(0),flags=bytes[p+2];
   const time=timestamp+relative;
   if(item.id===ID.simpleBlock)keyframe=Boolean(flags&0x80);
   const lacing=flags&6;
   if(lacing&&p+3>=block.end)throw Error('WebM 视频帧不完整。');
   const count=lacing?bytes[p+3]+1:1;
   if(previous!==null&&time>previous)lastInterval=(time-previous)/count;
   previous=time;frameCount++;
   // A native per-frame duration takes precedence. The last timestamp spacing
   // supplies a duration when MediaRecorder omitted DefaultDuration.
   if(time>=latest){latest=time;latestFrameDuration=blockDuration??(defaultDuration?defaultDuration/scale*count:null);}
   if(keyframe&&time>=0)points.push({time,track,index,blockNumber});
  }
  cluster.blob=packed(ID.cluster,cluster.parts.filter(e=>![ID.crc,0xa7,0xab].includes(e.id)).map(e=>source.slice(e.start,e.end)));
 }
 if(!frameCount||!points.length)throw Error('WebM 没有可定位的关键帧。');
 const nativeDuration=floating(bytes,infoParts.find(e=>e.id===ID.duration));
 const duration=Math.max(latest+(latestFrameDuration??lastInterval??(1000000000/30/scale)),Number.isFinite(nativeDuration)?nativeDuration:0);
 const durationBytes=new Uint8Array(8);new DataView(durationBytes.buffer).setFloat64(0,duration);
 const newInfo=packed(ID.info,[...infoParts.filter(e=>![ID.duration,ID.crc].includes(e.id)).map(e=>source.slice(e.start,e.end)),packed(ID.duration,[durationBytes])]);
 const newTracks=source.slice(tracks.start,tracks.end),positions={};
 // Fixed-width SeekPosition values keep this header's length independent of
 // the offsets it contains, so positions need no iterative approximation.
 let offset=seekHead({}).size;
 positions[ID.info]=offset;offset+=newInfo.size;
 positions[ID.tracks]=offset;offset+=newTracks.size;
 for(const part of metadata)offset+=part.size;
 for(const cluster of clusters){cluster.position=offset;offset+=cluster.blob.size;}
 positions[ID.cues]=offset;
 points.sort((a,b)=>a.time-b.time);
 const cues=packed(ID.cues,points.map(point=>packed(0xbb,[uintElement(0xb3,point.time),packed(0xb7,[
  uintElement(0xf7,point.track),uintElement(0xf1,clusters[point.index].position,8),uintElement(0x5378,point.blockNumber)
 ])])));
 const body=[seekHead(positions),newInfo,newTracks,...metadata,...clusters.map(c=>c.blob),cues];
 return {blob:new Blob([source.slice(0,segment.start),packed(ID.segment,body)],{type:'video/webm'}),durationMs:duration*scale/1000000,width,height};
}
