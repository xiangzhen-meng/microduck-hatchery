// Incremental reader; network chunks may split either metadata or image bytes.
export class FrameDecoder {
 constructor(){this.buffer=new Uint8Array(0);this.meta=null;this.headerLength=null;}
 push(chunk){
  const joined=new Uint8Array(this.buffer.length+chunk.length);joined.set(this.buffer);joined.set(chunk,this.buffer.length);this.buffer=joined;
  const packets=[];
  while(true){
   if(this.headerLength===null){if(this.buffer.length<4)break;this.headerLength=new DataView(this.buffer.buffer,this.buffer.byteOffset,4).getUint32(0);if(this.headerLength<2||this.headerLength>262144)throw Error('画面元数据长度无效');this.buffer=this.buffer.subarray(4);}
   if(this.meta===null){if(this.buffer.length<this.headerLength)break;this.meta=JSON.parse(new TextDecoder().decode(this.buffer.subarray(0,this.headerLength)));this.buffer=this.buffer.subarray(this.headerLength);if(!Number.isInteger(this.meta.payload_size)||this.meta.payload_size<0||this.meta.payload_size>4194304)throw Error('画面长度无效');}
   if(this.buffer.length<this.meta.payload_size)break;
   packets.push({metadata:this.meta,blob:new Blob([this.buffer.slice(0,this.meta.payload_size)],{type:this.meta.image_mime||'image/png'})});
   this.buffer=this.buffer.subarray(this.meta.payload_size);this.meta=null;this.headerLength=null;
  }
  return packets;
 }
}
