import { FrameDecoder } from './frame-stream.js';
import { StudioApi } from '../api.js';
export class ViewerTransport {
    constructor(wid) { this.api = new StudioApi(); this.wid = wid; }
    path(tail) { return this.api.workspace(this.wid, tail); }
    request(tail, method = 'GET', body, scope = 'metadata') { return this.api.request(this.path(tail), method, body, scope); }
    async frame(sid, after, signal) {
        const response = await fetch('/api/v1' + this.path(`/visualizations/${encodeURIComponent(sid)}/frame?after_seq=${after}`), { signal });
        if (response.status === 204) return null;
        if (!response.ok) throw new Error((await response.json()).error?.message || '画面读取失败');
        const metadata = {};
        for (const key of ['generation', 'frame_seq', 'episode', 'control_step', 'sim_time']) metadata[key] = Number(response.headers.get('X-' + key.replaceAll('_', '-')));
        metadata.session_id = response.headers.get('X-session-id');
        return { ...metadata, blob: await response.blob() };
    }
    async stream(sid,after,signal,onPacket){
        const response=await fetch('/api/v1'+this.path(`/visualizations/${encodeURIComponent(sid)}/stream?after_seq=${after}`),{signal});
        if(!response.ok)throw Error((await response.json()).error?.message||'画面连接失败');
        const reader=response.body.getReader(),decoder=new FrameDecoder();
        try{while(true){const {value,done}=await reader.read();if(done)break;for(const packet of decoder.push(value))onPacket(packet.metadata,packet.blob);}}finally{reader.releaseLock();}
    }
    stop(sid, keepalive = false) {
        if (!sid) return Promise.resolve();
        return fetch('/api/v1' + this.path(`/visualizations/${encodeURIComponent(sid)}`), { method: 'DELETE', headers: {'Content-Type':'application/json'}, body: '{}', keepalive });
    }
}

let commandCounter=0;
export function newCommandId(){
 if(typeof globalThis.crypto?.randomUUID==='function')return globalThis.crypto.randomUUID();
 const bytes=new Uint32Array(4);if(globalThis.crypto?.getRandomValues)globalThis.crypto.getRandomValues(bytes);else for(let i=0;i<4;i++)bytes[i]=Math.floor(Math.random()*4294967296);
 return Date.now().toString(36)+'-'+(++commandCounter).toString(36)+'-'+Array.from(bytes,n=>n.toString(16)).join('-');
}
