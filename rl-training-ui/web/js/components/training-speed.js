import { esc, number } from './dom.js';

const labels = { normal: '正常', slow: '慢', very_slow: '巨慢', stale: '等待更新', unavailable: '采样中' };
const periods = { normal: 1.8, slow: 2.8, very_slow: 4.4 };
const fixedBands = { slow_seconds: 4, very_slow_seconds: 8 };

export function refreshTiming(timing, observedAt) {
    if (!timing) return null;
    const result = { ...timing };
    for (const key of ['baseline_seconds', 'ratio', 'slow_ratio', 'very_slow_ratio', 'sample_count']) delete result[key];
    // Normalize older server responses too, without restarting a policy test.
    Object.assign(result, fixedBands, { classification: 'fixed_intervals' });
    const seconds = result.seconds_per_iteration;
    const measured = Number.isFinite(seconds) && seconds > 0;
    // Use the queue server's clock, including for cached legacy snapshots.
    if (Number.isFinite(observedAt) && Number.isFinite(timing.observed_at)) {
        result.age_seconds = Math.max(0, observedAt - timing.observed_at);
    }
    result.fresh = measured && (Number.isFinite(result.age_seconds) ? result.age_seconds <= Math.max(60, 3 * seconds) : timing.fresh === true);
    result.state = !measured ? 'unavailable' : !result.fresh ? 'stale' : seconds >= fixedBands.very_slow_seconds ? 'very_slow' : seconds >= fixedBands.slow_seconds ? 'slow' : 'normal';
    return result;
}

export function timingFromSnapshot(snapshot, observedAt) {
    return refreshTiming(snapshot.training_timing || snapshot.metrics?.find(m => m.tag === 'Perf/iteration_time')?.training_timing, observedAt);
}

export function queueProgress(job) {
    const p = job.progress || {}, t = refreshTiming(p.timing) || {};
    const done = p.completed_this_run, planned = p.planned_this_run ?? job.planned_iterations;
    const pct = planned > 0 && Number.isFinite(done) ? Math.max(0, Math.min(100, done / planned * 100)) : 0;
    const running = job.status === 'running';
    const measured = Number.isFinite(t.seconds_per_iteration) && t.seconds_per_iteration > 0;
    const pace = running ? (labels[t.state] ? t.state : 'unavailable') : 'inactive';
    const animated = running && t.fresh === true && pace in periods;
    const period = periods[pace] || 1;
    // Rows refresh every five seconds; keep the animation phase continuous.
    const phase = (Date.now() / 1000) % period;
    const title = [
        t.source === 'event_interval_mean' ? '日志时间间隔 / 实际迭代数，显示区间平均耗时。' : '最新完成的 iteration：原生日志中的采样耗时 + 策略更新耗时，不含权重保存和日志刷盘。',
        measured && t.source === 'native_profiler' ? `采样耗时（s）：${number(t.collection_seconds, 2)}；更新耗时（s）：${number(t.learning_seconds, 2)}。` : measured ? '' : '日志尚未提供耗时。',
        `固定耗时区间（s）：正常 < ${fixedBands.slow_seconds}；慢 ${fixedBands.slow_seconds} ≤ 耗时 < ${fixedBands.very_slow_seconds}；巨慢 ≥ ${fixedBands.very_slow_seconds}。`,
        pace === 'stale' ? '当前日志未及时更新，保留最后一次耗时并停止动画。' : '',
    ].filter(Boolean).join('\n');
    const caption = pace === 'stale' ? '上次每轮（s）' : t.source === 'event_interval_mean' ? '平均每轮（s）' : '每轮耗时（s）';
    const badge = running ? labels[pace] : measured ? '最后一轮' : '';
    return `<div class="queue-iteration queue-pace-${pace}" data-speed="${pace}">
        <div class="mono">${number(done, 0)} / ${number(planned, 0)}</div>
        <div class="queue-progress${animated ? ' is-shimmering' : ''}" style="--queue-shimmer-period:${period}s;--queue-shimmer-phase:-${phase}s" aria-label="本次训练完成 ${number(pct, 1)}%"><i style="width:${pct}%"></i></div>
        <div class="queue-speed" title="${esc(title)}"><span>${caption} <strong class="mono">${measured ? number(t.seconds_per_iteration, 2) : '—'}</strong></span>${badge ? `<span class="queue-speed-label">${badge}</span>` : ''}</div>
    </div>`;
}
