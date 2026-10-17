"""CPU checks of scheduling; this fixture performs no rendering or simulation."""
import threading,time,unittest
from workers.evaluation.pipeline import RenderPipeline

class PipelineTests(unittest.TestCase):
 def test_slow_renderer_keeps_latest_snapshot_and_camera_keeps_physics_state(self):
  entered=threading.Event();release=threading.Event();frames=[];render_threads=[]
  class Renderer:
   pose_error=0;timings={'render_ms':1};calls=0
   def __init__(self,*args):render_threads.append(threading.get_ident())
   def image(self,snapshot):
    self.calls+=1
    if self.calls==1:entered.set();release.wait(2)
    return bytes([snapshot])
   def camera_control(self,command):render_threads.append(threading.get_ident())
   def close(self):render_threads.append(threading.get_ident())
  pipeline=RenderPipeline(None,{'display_fps':100},lambda meta,image:frames.append((meta,image)),Renderer)
  def meta(step):return {'generation':1,'control_step':step,'sim_time':step*.02,'diagnostics':{'source':'CPU scheduling fixture'}}
  def wait(predicate):
   end=time.monotonic()+2
   while not predicate() and time.monotonic()<end:time.sleep(.005)
   self.assertTrue(predicate())
  try:
   self.assertTrue(pipeline.ready.wait(1));pipeline.offer(1,meta(1));self.assertTrue(entered.wait(1))
   started=time.monotonic()
   for i in range(2,100):pipeline.offer(i,meta(i))
   self.assertLess(time.monotonic()-started,.2)
   release.set();wait(lambda:len(frames)>=2)
   self.assertEqual(frames[1][0]['control_step'],99);self.assertEqual(frames[1][1],bytes([99]))
   pipeline.camera_control({'generation':1,'command_id':'camera-confirm','mode':'orbit'})
   wait(lambda:len(frames)>=3)
   self.assertEqual(frames[2][0]['control_step'],99);self.assertEqual(frames[2][0]['sim_time'],1.98)
   self.assertEqual(frames[2][0]['last_camera_command_id'],'camera-confirm')
   self.assertTrue(all(t==pipeline.thread.ident for t in render_threads));self.assertNotEqual(pipeline.thread.ident,threading.get_ident())
  finally:release.set();pipeline.close()
  self.assertFalse(pipeline.thread.is_alive());self.assertIsNone(pipeline.error)
