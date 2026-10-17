"""Native, interactive model view. No policy, no dynamics integration."""
import json,os,queue,signal,struct,sys,threading,time,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
request=Path(sys.argv[1]).resolve();spec=json.loads(request.read_text());os.chdir(request.parent)
channel=os.fdopen(int(os.environ['RL_UI_CHANNEL_FD']),'wb',buffering=0)
stopping=threading.Event();commands=queue.Queue(maxsize=256)
def send(data,payload=b''):
    data['payload_size']=len(payload);raw=json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
    channel.write(struct.pack('!I',len(raw))+raw+payload)
def inputs():
    for line in sys.stdin:
        try:commands.put(json.loads(line),timeout=1)
        except (ValueError,queue.Full):continue
    stopping.set()
signal.signal(signal.SIGTERM,lambda *_:stopping.set())
threading.Thread(target=inputs,daemon=True).start();renderer=None
try:
    import mujoco
    from workers.evaluation.rendering import NativeRenderer
    model=mujoco.MjModel.from_binary_path(str(request.parent/'selected-model.mjb'))
    renderer=NativeRenderer(None,spec['profile'],static_model=model)
    send({'kind':'status','status':'paused','message':'模型查看已就绪；可拖动旋转和缩放。未进行物理步进。','generation':1})
    seq=0;next_frame=0
    while not stopping.is_set():
        changed=False
        for _ in range(64):
            try:command=commands.get_nowait()
            except queue.Empty:break
            if command.get('generation')==1 and command.get('action')=='camera':renderer.camera_control(command);changed=True
        if changed or next_frame == 0:
            seq+=1
            send({'kind':'frame','image_mime':'image/jpeg','session_id':spec['session_id'],'generation':1,'frame_seq':seq,'episode':0,'control_step':0,'sim_time':0,
                  'diagnostics':{'source':'model-inspection','reward':None,'action':None,'terminal':False,'reward_terms':[],
                                 'qpos':renderer.data.qpos.tolist(),'qvel':renderer.data.qvel.tolist(),'ctrl':renderer.data.ctrl.tolist(),
                                 'contact_count':None,'contact_notice':'静态模型查看，未执行仿真。'}},renderer.image())
            next_frame=time.monotonic()+1/spec['profile']['display_fps']
        time.sleep(.01)
    send({'kind':'status','status':'stopped','message':'模型查看已停止。'})
except Exception as exc:
    traceback.print_exc(file=sys.stderr);send({'kind':'status','status':'failed','message':str(exc)})
finally:
    if renderer:renderer.close()
    channel.close()
