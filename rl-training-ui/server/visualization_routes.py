"""Visualization transport, separate from existing training/log routes."""
from server.domain import ApiError
from server.visualization_stream import stream_frames

def dispatch_visualization(handler, wid, tail, query):
    sv, method = handler.server.services, handler.command
    if tail == ['models']:
        if method == 'GET': handler.reply(sv['models'].list(wid)); return True
        if method == 'POST': handler.reply(sv['models'].import_model(wid, handler.body()), 201); return True
    if len(tail) == 2 and tail[0] == 'models' and method == 'GET':
        handler.reply(sv['models'].details(wid, tail[1])); return True
    if len(tail) == 3 and tail[0] == 'models' and tail[2] == 'preview' and method == 'POST':
        body = handler.body(); body['model_id'] = tail[1]
        handler.reply(sv['visualizations'].preview_model(wid, body), 202); return True
    if len(tail) == 3 and tail[0] == 'runs' and tail[2] == 'checkpoints' and method == 'GET':
        handler.reply(sv['checkpoints'].list(wid, tail[1])); return True
    if tail == ['evaluation-profiles'] and method == 'GET':
        tid = query.get('task_id', [''])[0]
        handler.reply([sv['evaluation_profiles'].get(wid, tid, 'registered-play-v1')]); return True
    if not tail or tail[0] != 'visualizations': return False
    service, manager = sv['visualizations'], sv['evaluation_manager']
    if tail == ['visualizations', 'preflight'] and method == 'POST':
        handler.reply(service.preflight(wid, handler.body())); return True
    if len(tail) == 1 and method == 'POST':
        handler.reply(service.start(wid, handler.body()), 202); return True
    if len(tail) >= 2:
        sid = tail[1]
        s = manager.get(wid, sid)
        if len(tail) == 2:
            if method == 'GET': handler.reply(manager.public(s)); return True
            if method == 'DELETE': handler.body(); handler.reply(manager.stop(wid, sid)); return True
        if len(tail) == 3 and tail[2] == 'controls' and method == 'POST':
            handler.reply(service.control(wid, sid, handler.body()), 202); return True
        if len(tail) == 3 and tail[2]=='stream' and method=='GET':
            try:after=int(query.get('after_seq',['0'])[0])
            except ValueError:raise ApiError(422,'frame_sequence','帧序号无效')
            stream_frames(handler,manager,wid,sid,after);return True
        if len(tail) == 3 and method == 'GET':
            with s['_lock']:
                if tail[2] == 'frame':
                    try: after = int(query.get('after_seq', ['0'])[0])
                    except ValueError: raise ApiError(422, 'frame_sequence', '帧序号无效')
                    if not s['_frames'] or s['frame_seq'] <= after:
                        handler.send_bytes(b'', 'image/png', 204); return True
                    metadata, frame = next(reversed(s['_frames'].values()))
                    headers = {f'X-{key.replace("_", "-")}': str(metadata[key]) for key in ('session_id', 'generation', 'frame_seq', 'episode', 'control_step', 'sim_time')}
                    handler.send_bytes(frame, metadata.get('image_mime','image/png'), headers=headers); return True
                if tail[2] == 'state':
                    try: seq = int(query.get('frame_seq', [str(s['frame_seq'])])[0])
                    except ValueError: raise ApiError(422, 'frame_sequence', '帧序号无效')
                    frame = s['_frames'].get(seq)
                    if not frame: raise ApiError(409, 'frame_expired', '该帧已过期，请取得最新画面')
                    handler.reply(frame[0]); return True
    raise ApiError(404, 'route_missing', '可视化接口不存在')
