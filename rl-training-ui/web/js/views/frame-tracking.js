import { esc, withUnit } from '../components/dom.js';
const value=x=>typeof x==='number'&&Number.isFinite(x)?x.toFixed(3):'—';
const percent=x=>typeof x==='number'&&Number.isFinite(x)?(x*100).toFixed(1):'—';
const axes=['x','y','yaw'];
const table=(row,columns)=>`<table class="frame-tracking-table"><thead><tr><th>速度轴</th>${columns.map(([key,label])=>`<th>${withUnit(label,key.startsWith('relative_')?'%':'')}</th>`).join('')}</tr></thead><tbody>${axes.map((axis,i)=>`<tr><th>${esc(withUnit(axis,row.units?.[i]||(i===2?'rad/s':'m/s')))}</th>${columns.map(([key])=>`<td>${key.startsWith('relative_')?percent(row[key]?.[i]):value(row[key]?.[i])}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
function relativeNote(row){
 const thresholds=row.relative_min_target;
 return Array.isArray(thresholds)?`|目标| 小于 ${thresholds.map((v,i)=>`${esc(withUnit(axes[i],row.units?.[i]||(i===2?'rad/s':'m/s')))}：${esc(value(v))}`).join(' · ')} 时不计算相对误差。`:'目标接近零时不计算相对误差；本会话未提供阈值。';
}
function corridorPanel(c){
 if(!c)return '';
 const cm=x=>typeof x==='number'&&Number.isFinite(x)?(x*100).toFixed(2):'—';
 const state=c.active?(c.outside?'越界':'区域内'):'未启用';
 return `<section class="frame-velocity"><div class="frame-tracking-title"><strong>纯平移条形区域 · ${esc(state)}</strong><span class="small muted">command ${esc(c.command_counter)}</span></div><p class="frame-tracking-note">半宽 ±${cm(c.half_width_m)} cm · 横向偏移 ${cm(c.abs_offset_m)} cm · 越界 ${cm(c.excess_m)} cm · 罚分 ${value(c.penalty_per_s)} /s</p><p class="frame-tracking-note">${esc(c.notice)}</p></section>`;
}
export function frameTracking(diagnostics){
 if(!diagnostics)return '<p class="small muted">等待同帧 command 与实际速度。</p>';
 const commands=diagnostics.commands||[],tracking=diagnostics.velocity_tracking||[];
 const summary=corridorPanel(diagnostics.translation_corridor)+(commands.length?commands.map(c=>`<div class="frame-command"><strong class="mono">${esc(c.name)}</strong><span class="badge readonly">${c.fixed?'固定目标':c.held?'手动保持':'任务采样'}</span>${c.kind==='velocity'&&tracking.some(r=>r.command_name===c.name)?'':`<span class="mono">${esc((c.values||[]).map(value).join(' / '))}</span>`}</div>`).join(''):'<p class="small muted">未采集 command。</p>');
 return `<h3 class="frame-tracking-heading">当前 command</h3>${summary}${tracking.length?tracking.map(row=>`<section class="frame-velocity"><div class="frame-tracking-title"><strong>速度跟踪</strong><span class="small muted">${esc(row.command_name)} · 机体坐标系</span></div>${table(row,[['target','目标'],['actual','实际'],['error','误差'],['relative_error','相对误差']])}<p class="frame-tracking-note">误差 = 实际 − 目标；相对误差 = |误差| / |目标|。${relativeNote(row)}</p><details class="frame-error-statistics" data-command="${esc(row.command_name)}"><summary>本回合误差统计 · ${row.samples||0} 个控制步</summary>${table(row,[['mae','MAE'],['rmse','RMSE'],['relative_mae','MAPE'],['relative_rmse','RMSPE']])}<p class="frame-tracking-note">每控制步采样；重置清空。MAE / RMSE 为绝对误差统计，MAPE / RMSPE 为逐步相对误差的均值 / 均方根。相对误差有效步 x / y / yaw：${Array.isArray(row.relative_samples)?row.relative_samples.map(n=>esc(n)).join(' / '):'未采集'}。</p></details></section>`).join(''):'<p class="frame-tracking-note">当前帧未采集三轴速度跟踪；姿态 command 不作为速度目标。</p>'}`;
}

export function updateFrameTracking(host,diagnostics){
 const opened=new Set(Array.from(host.querySelectorAll('details[open]'),d=>d.dataset.command));
 host.innerHTML=frameTracking(diagnostics);
 host.querySelectorAll('details').forEach(d=>d.open=opened.has(d.dataset.command));
}
