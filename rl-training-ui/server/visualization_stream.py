"""Latest-frame HTTP stream: one packet carries image and immutable diagnostics."""
import json
import struct
import time
from server.domain import ApiError

def stream_frames(handler, manager, wid, sid, after):
    session=manager.get(wid,sid)
    with session['_lock']:
        if session.get('_streams',0)>=2:raise ApiError(409,'stream_limit','当前会话已有画面连接')
        session['_streams']=session.get('_streams',0)+1
    # Explicit chunks are flushed so remote forwarding need not buffer a response.
    handler.send_response(200)
    handler.send_header('Content-Type','application/x-rl-frame-stream')
    handler.send_header('Transfer-Encoding','chunked')
    handler.send_header('Cache-Control','no-store, no-transform')
    handler.send_header('X-Accel-Buffering','no')
    handler.send_header('X-Content-Type-Options','nosniff')
    handler.end_headers()
    def packet(metadata, image=b''):
        raw=json.dumps(dict(metadata,payload_size=len(image)),ensure_ascii=False,allow_nan=False).encode()
        body=struct.pack('!I',len(raw))+raw+image
        handler.wfile.write(f'{len(body):X}\r\n'.encode()+body+b'\r\n');handler.wfile.flush()
    handler.connection.settimeout(10)
    last_status=None;last_write=0
    try:
        while True:
            with session['_changed']:
                session['_last_seen']=time.monotonic()
                signature=(session['status'],session['message'],session['generation'],session.get('last_command_id'))
                state=manager.public(session) if signature!=last_status else None
                frame=next(reversed(session['_frames'].values())) if session['_frames'] and session['frame_seq']>after else None
                ended=session['status'] in ('stopped','failed','finished')
                if state is None and frame is None and not ended and time.monotonic()-last_write<2:
                    session['_changed'].wait(.5);continue
            if state is not None:
                packet({'kind':'session','data':state});last_status=signature;last_write=time.monotonic()
            if frame:
                metadata,image=frame
                packet(metadata,image);after=metadata['frame_seq'];last_write=time.monotonic()
            if ended:break
            if time.monotonic()-last_write>=2:packet({'kind':'heartbeat'});last_write=time.monotonic()
        handler.wfile.write(b'0\r\n\r\n');handler.wfile.flush()
    except (BrokenPipeError,ConnectionResetError,TimeoutError,OSError):
        handler.close_connection=True
    finally:
        with session['_lock']:session['_streams']-=1
