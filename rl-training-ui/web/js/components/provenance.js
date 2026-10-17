import { esc, number } from './dom.js';
export const metricValue = (snapshot, tag) => snapshot?.metrics.find(m => m.tag === tag && m.quality === 'valid')?.value ?? null;
export function metricSource(snapshot, tag) {
    const record = snapshot?.metrics.find(m => m.tag === tag);
    if (!record) return '日志未记录：' + tag;
    return `${snapshot.source === 'fixture' ? '合成样例' : snapshot.run_path}\n${tag}\nvalue ${record.value} · step ${record.step} · ${record.source_timestamp}`;
}
export function measured(value, digits = 2) {
    if (value === null || value === undefined || !Number.isFinite(value)) return '—';
    return value !== 0 && Math.abs(value) < 0.5 * 10 ** -digits ? value.toExponential(2) : number(value, digits);
}
export function sourceNotice(snapshot) {
    if (!snapshot) return '';
    return `<p class="source-notice" id="metric-source">${snapshot.source === 'fixture' ? '合成样例数据，用于演示' : 'TensorBoard 日志实测'} · <span class="mono">${esc(snapshot.run_path)}</span><br>任务归属：${esc(snapshot.task_id || '未记录；不关联任务配置')} · 最后指标：${esc(snapshot.last_metric_at || '未记录')}</p>`;
}
export function matchesTask(snapshot, workspaceId, taskId, runId) {
    return !!snapshot && snapshot.workspace_id === workspaceId && snapshot.run_id === runId && snapshot.task_id === taskId;
}
