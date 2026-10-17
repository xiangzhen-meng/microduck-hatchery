// Small parameter editors stay in the top layer, outside the viewer's layout.
let serial = 0;
export function positionControlPanel(panel, trigger) {
 const anchor = trigger.getBoundingClientRect(), gap = 8, edge = 12;
 const width = Math.min(360, innerWidth - edge * 2);
 panel.style.width = width + 'px';
 panel.style.maxHeight = Math.min(420, innerHeight - edge * 2) + 'px';
 const height = panel.getBoundingClientRect().height;
 panel.style.left = Math.max(edge, Math.min(anchor.right - width, innerWidth - width - edge)) + 'px';
 const below = anchor.bottom + gap, above = anchor.top - height - gap;
 panel.style.top = Math.max(edge, Math.min(below + height <= innerHeight - edge ? below : above, innerHeight - height - edge)) + 'px';
}
export function openControlPanel(panel, trigger) {
 if (!panel || !trigger || trigger.disabled) return;
 if (typeof panel.showPopover === 'function') {
  if (!panel.matches(':popover-open')) panel.showPopover();
 } else panel.hidden = false;
 positionControlPanel(panel, trigger);
 trigger.setAttribute('aria-expanded', 'true');
 panel.querySelector('input:not([disabled]),select:not([disabled])')?.focus({preventScroll: true});
}
export function bindControlPanels(host) {
 const panels = new Set();
 function close(panel) {
  if (typeof panel.hidePopover === 'function') { if (panel.matches(':popover-open')) panel.hidePopover(); }
  else panel.hidden = true;
  const trigger = panel.closest('form')?.querySelector('[data-control-toggle]');
  trigger?.setAttribute('aria-expanded', 'false');
 }
 function toggle(event) {
  const trigger = event.target.closest('[data-control-toggle]');
  const panel = trigger?.closest('form')?.querySelector('[data-control-panel]');
  if (panel && !trigger.disabled) {
   if (!panel.id) { panel.id = 'control-panel-' + (++serial); trigger.setAttribute('aria-controls', panel.id); }
   panels.add(panel);
   if (panel.matches(':popover-open') || (!panel.showPopover && !panel.hidden)) close(panel);
   else openControlPanel(panel, trigger);
  }
  const closer = event.target.closest('[data-control-close]');
  if (closer) { const target = closer.closest('[data-control-panel]'); close(target); target.closest('form')?.querySelector('[data-control-toggle]')?.focus(); }
 }
 function onToggle(event) {
  if (event.target.matches?.('[data-control-panel]'))
   event.target.closest('form')?.querySelector('[data-control-toggle]')?.setAttribute('aria-expanded', String(event.newState === 'open'));
 }
 function reposition() {
  for (const panel of panels) if (panel.isConnected && panel.matches(':popover-open')) positionControlPanel(panel, panel.closest('form').querySelector('[data-control-toggle]'));
 }
 function closeAll() { for (const panel of panels) close(panel); panels.clear(); }
 host.addEventListener('click', toggle);host.addEventListener('toggle', onToggle, true);
 window.addEventListener('resize', reposition);window.addEventListener('scroll', reposition, true);
 return {close: closeAll, destroy() { closeAll();host.removeEventListener('click', toggle);host.removeEventListener('toggle', onToggle, true);window.removeEventListener('resize', reposition);window.removeEventListener('scroll', reposition, true); }};
}
