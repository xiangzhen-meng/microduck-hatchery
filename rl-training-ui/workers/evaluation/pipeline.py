"""One pending immutable frame. GL and encoding belong to this thread only."""
import threading
import time

class RenderPipeline:
 def __init__(self,environment,profile,send,renderer_factory=None):
  self.condition=threading.Condition();self.pending=None;self.camera=[];self.closed=False;self.error=None;self.ready=threading.Event();self.profile=profile;self.send=send;self.environment=environment;self.factory=renderer_factory
  self.thread=threading.Thread(target=self._run,name='native-renderer',daemon=True);self.thread.start()
 def offer(self,snapshot,metadata):
  with self.condition:self.pending=(snapshot,metadata);self.condition.notify()
 def camera_control(self,command):
  with self.condition:
   if len(self.camera)>=64:self.camera.pop(0)
   self.camera.append(command);self.condition.notify()
 def _run(self):
  renderer=None;previous=None;seq=0;next_frame=0;last_camera=None
  try:
   if self.factory is None:
    from workers.evaluation.rendering import NativeRenderer
    self.factory=NativeRenderer
   renderer=self.factory(self.environment,self.profile);self.ready.set()
   while True:
    with self.condition:
     while not self.closed and (not self.pending and not self.camera or time.monotonic()<next_frame):
      self.condition.wait(max(.001,next_frame-time.monotonic()) if next_frame>time.monotonic() else .5)
     if self.closed:return
     frame=self.pending or previous;self.pending=None;commands=self.camera;self.camera=[]
    if frame is None:continue
    snapshot,metadata=frame
    if previous and previous[1]['generation']!=metadata['generation']:last_camera=None
    future=[]
    for command in commands:
     if command.get('generation',0)>metadata['generation']:future.append(command)
     if command.get('generation')==metadata['generation']:renderer.camera_control(command);last_camera=command.get('command_id')
    if future:
     with self.condition:self.camera=future+self.camera
    render_started=time.monotonic();image=renderer.image(snapshot);seq+=1
    diagnostics=dict(metadata['diagnostics'],render_pose_max_error_m=renderer.pose_error)
    telemetry=dict(metadata.get('telemetry',{}),**renderer.timings,image_bytes=len(image))
    self.send(dict(metadata,kind='frame',frame_seq=seq,diagnostics=diagnostics,telemetry=telemetry,last_camera_command_id=last_camera,image_mime='image/png' if self.profile.get('image_format')=='png' else 'image/jpeg'),image)
    previous=frame;next_frame=render_started+1/self.profile['display_fps']
  except Exception as exc:self.error=exc;self.ready.set()
  finally:
   if renderer:renderer.close()
 def close(self):
  with self.condition:self.closed=True;self.condition.notify_all()
  self.thread.join(timeout=5)
