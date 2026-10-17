import { resetRemote } from '../views/remote-controls.js';

// Recovery starts are reset operations, separate from policy command targets.
export function createTaskResets(host, send, onError) {
 let signature = '', descriptor = null, ready = false, disposed = false;
 let currentFrame = null, pending = null, sending = false, epoch = 0;
 const feedback = text => { const node = host.querySelector('[data-pose-feedback]'); if (node) node.textContent = text; };
 function refresh() {
  const enabled = ready && Boolean(currentFrame) && !pending && !sending;
  host.querySelectorAll('button,select').forEach(node => node.disabled = !enabled);
  for (const button of host.querySelectorAll('[data-pose-id]'))
   button.setAttribute('aria-pressed', String(currentFrame?.diagnostics.initial_pose?.id === button.dataset.poseId));
 }
 function setProtocol(protocol) {
  const data = protocol?.task_resets || null, next = JSON.stringify(data);
  if (next === signature) return;
  signature = next; descriptor = data; ++epoch; pending = null; sending = false; currentFrame = null;
  host.hidden = !data?.poses?.length;
  host.innerHTML = host.hidden ? '' : resetRemote(data);
  refresh();
 }
 function setReady(value) {
  ready = value;
  if (!value) { ++epoch; sending = false; pending = null; currentFrame = null; }
  refresh();
 }
 async function click(event) {
  const button = event.target.closest('[data-pose-id]');
  if (!button || button.disabled || disposed) return;
  const poseId = button.dataset.poseId;
  if (!descriptor.poses.some(p => p.id === poseId)) return;
  const version = epoch, generation = currentFrame.generation;
  sending = true; feedback('正在初始化…'); refresh();
  try {
   const result = await send({action: 'task_reset', pose_id: poseId});
   if (disposed || version !== epoch || !ready) return;
   if (result) {
    pending = {id: result.command_id, generation};
    feedback('等待新回合画面…');
    if (currentFrame) update(currentFrame);
   }
  } catch (error) {
   if (!disposed && version === epoch) { feedback(error.message); onError(error); }
  } finally { if (version === epoch) { sending = false; refresh(); } }
 }
 function update(frame) {
  if (currentFrame && frame.generation < currentFrame.generation) return;
  currentFrame = frame;
  const pose = frame.diagnostics.initial_pose, node = host.querySelector('[data-pose-current]');
  if (node && pose) node.textContent = '初始化：' + pose.label;
  if (pending && frame.generation > pending.generation && pose?.applied_command_id === pending.id) {
   feedback('已重置 · 已暂停'); pending = null;
  }
  refresh();
 }
 host.addEventListener('click', click);
 return {setProtocol, setReady, update, destroy() { disposed = true; ++epoch; host.removeEventListener('click', click); }};
}
