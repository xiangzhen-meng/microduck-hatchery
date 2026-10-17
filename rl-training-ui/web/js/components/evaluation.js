import { esc, number } from './dom.js';
import { measured, metricSource } from './provenance.js';
import { isWalkingEvaluation, walkingEvaluationData, walkingEvaluationPanel } from './walking-evaluation.js';

const PREFIX = 'Metrics/independent_recovery/';
const CLASSES = [['sitting', '坐姿'], ['front', '前趴'], ['back_left', '左侧仰卧'],
    ['back_right', '右侧仰卧'], ['back_flat', '平躺仰卧']];
const valid = metric => metric?.quality === 'valid' && Number.isFinite(metric.value);

export function isEvaluationMetric(tag) {
    return tag.startsWith(PREFIX) || tag.startsWith('Metrics/independent_velocity/') || tag.startsWith('Metrics/independent_evaluation/') ||
        tag === 'Perf/independent_evaluation_s';
}

export function evaluationData(snapshot, report = null) {
    if (isWalkingEvaluation(snapshot,report)) return walkingEvaluationData(snapshot,report);
    const metrics = new Map((snapshot?.metrics || []).filter(m => isEvaluationMetric(m.tag)).map(m => [m.tag, m]));
    const anchor = metrics.get(PREFIX + 'overall/success_rate');
    const step = valid(anchor) && Number.isInteger(anchor.step) && anchor.step >= 0 ? anchor.step : null;
    // A checkpoint's results must never borrow a field from another checkpoint.
    const metric = (group, key) => {
        const item = metrics.get(`${PREFIX}${group}/${key}`);
        return step !== null && valid(item) && item.step === step ? item : null;
    };
    const complete = metric('overall', 'attempts') && metric('overall', 'successes');
    const savedMetric = (group, key) => {
        const value = (group === 'overall' ? report?.overall : report?.classes?.[group])?.[key];
        return Number.isFinite(value) ? {value, step: report.iteration, quality: 'valid',
            source_path: `${group === 'overall' ? 'overall' : 'classes.' + group}.${key}`} : null;
    };
    return { step: report ? report.iteration : complete ? step : null,
        metric: report ? savedMetric : complete ? metric : () => null,
        active: metrics.get('Metrics/independent_evaluation/background_active'),
        queued: metrics.get('Metrics/independent_evaluation/queued_checkpoints'),
        failed: metrics.get(PREFIX + 'evaluation_failed'),
        timestamp: report ? report.completed_at : complete ? anchor.source_timestamp : null };
}

export function evaluationPanel(snapshot, {report = null, history = null, selected = '', loading = false, error = '', warnings = [], emptyMessage = ''} = {}) {
    if (isWalkingEvaluation(snapshot,report)) return walkingEvaluationPanel(snapshot,{report,history,selected,loading,error,warnings,emptyMessage});
    const data = evaluationData(snapshot, report), config = snapshot?.effective_config || {};
    const value = (group, key) => data.metric(group, key)?.value ?? null;
    const percent = v => v === null ? '未采集' : measured(v * 100, 2) + '%';
    const cell = (group, key, format = v => measured(v, 2)) => {
        const item = data.metric(group, key);
        const source = report ? `${snapshot.run_path}/evaluations/${report.filename}\n${item?.source_path}\niteration ${report.iteration} · ${report.completed_at}` : item ? metricSource(snapshot, item.tag) : '';
        return `<td class="mono ${item ? '' : 'muted'}" title="${esc(item ? source : '该 checkpoint 未采集此项')}">${esc(item ? format(item.value) : '未采集')}</td>`;
    };
    const date = value => value ? new Date(value).toLocaleString('zh-CN', {hour12:false, timeZone:'Asia/Shanghai'}) : '未采集';
    const picker = snapshot ? `<div class="evaluation-history-controls"><label for="evaluation-history-select">评估历史 <span class="muted">${history === null ? '' : history.length + ' 次'}</span></label>
        <select id="evaluation-history-select" aria-label="选择历史评估" ${history?.length ? '' : 'disabled'}>
        ${history?.length ? history.map((item, index) => `<option value="${item.iteration}" ${selected === String(item.iteration) || selected === '' && index === 0 ? 'selected' : ''} data-description="${esc(date(item.completed_at) + ' · 恢复成功率 ' + percent(item.overall.success_rate))}">${esc(item.checkpoint + ' · ' + date(item.completed_at))}</option>`).join('') : `<option value="">${loading ? '读取中…' : '暂无评估'}</option>`}</select>
        <button class="link-button" id="evaluation-history-refresh" ${loading ? 'disabled' : ''}>${loading ? '读取中…' : '刷新历史'}</button></div>
        ${error ? `<p class="form-error" role="status">${esc(error)}</p>` : ''}
        ${warnings.length ? `<details class="evaluation-history-warning"><summary>${warnings.length} 份报告暂不可读取</summary>${warnings.map(text => `<p>${esc(text)}</p>`).join('')}</details>` : ''}` : '';
    const heading = `<section class="section-panel environment-panel"><div class="environment-heading"><h2>独立评估</h2><span class="badge readonly">${esc(data.step === null ? '尚无完成结果' : 'model_' + data.step + '.pt')}</span></div>${picker}`;
    if (data.step === null) return heading + `<p class="environment-empty">${esc(snapshot ? emptyMessage || '暂无评估结果' : '请选择训练记录')}</p></section>`;

    const successes = value('overall', 'successes'), attempts = value('overall', 'attempts');
    const confidence = group => {
        const low = value(group, 'ci95_low'), high = value(group, 'ci95_high');
        return low === null || high === null ? '未采集' : percent(low) + ' – ' + percent(high);
    };
    const fact = (label, text) => `<div><dt>${esc(label)}</dt><dd>${esc(text)}</dd></div>`;
    const summary = `<dl class="environment-facts">${fact('评估 checkpoint / 轮数', `model_${data.step}.pt / ${number(data.step, 0)}`)}
        ${fact('恢复总成功率', percent(value('overall', 'success_rate')))}
        ${fact('成功次数 / 测试次数', `${number(successes, 0)} / ${number(attempts, 0)}`)}
        ${fact('95% 置信区间', confidence('overall'))}
        ${fact('结果写入时间', date(data.timestamp))}${report && Number.isFinite(report.duration_s) ? fact('本次评估耗时（s）', number(report.duration_s, 2)) : ''}</dl></section>`;
    const recovery = `<section class="section-panel environment-panel"><div class="environment-heading"><h2>各姿态恢复结果</h2><span class="muted small">评估轮数 ${esc(number(data.step, 0))}</span></div>
        <div class="environment-table-wrap"><table class="environment-table"><thead><tr><th>起始姿态</th><th>成功 / 测试次数</th><th>恢复成功率</th><th>95% 置信区间</th><th>成功回合平均恢复时间（s）</th><th>恢复后未再跌倒比例</th></tr></thead><tbody>${CLASSES.map(([group, label]) =>
            `<tr><td>${esc(label)}</td><td class="mono">${esc(number(value(group, 'successes'), 0))} / ${esc(number(value(group, 'attempts'), 0))}</td>${cell(group, 'success_rate', percent)}<td class="mono">${esc(confidence(group))}</td>${cell(group, 'mean_recovery_s')}${cell(group, 'follow_no_refall_rate', percent)}</tr>`).join('')}</tbody></table></div>
        <p class="environment-note">平均恢复时间和恢复后未再跌倒比例只统计成功恢复的回合。初始站立不计入恢复成功率的分母。</p></section>`;
    const standing = `<section class="section-panel environment-panel"><div class="environment-heading"><h2>初始站立测试</h2></div><dl class="environment-facts">
        ${fact('测试次数', number(value('standing', 'episodes'), 0))}${fact('全程未跌倒比例', percent(value('standing', 'no_fall_rate')))}</dl></section>`;
    const tracking = `<section class="section-panel environment-panel"><div class="environment-heading"><h2>评估中的速度跟踪</h2></div><p class="environment-note">按测试回合的有效控制步计算误差，再对回合取均值；恢复姿态只统计成功恢复后的跟踪片段。相对误差只使用目标幅度大于 0.05 的样本。</p>
        <div class="environment-table-wrap"><table class="environment-table"><thead><tr><th>起始姿态</th><th>平面速度误差（m/s）</th><th>平面相对误差（%）</th><th>转向速度误差（rad/s）</th><th>转向相对误差（%）</th></tr></thead><tbody>${[['standing', '初始站立'], ...CLASSES].map(([group, label]) =>
            `<tr><td>${esc(label)}</td>${cell(group, 'mean_velocity_error_m_s', v => measured(v, 4))}${cell(group, 'mean_relative_velocity_error', percent)}${cell(group, 'mean_yaw_error_rad_s', v => measured(v, 4))}${cell(group, 'mean_relative_yaw_error', percent)}</tr>`).join('')}</tbody></table></div></section>`;
    const saved = key => report ? report.settings?.[key] : config['recovery_recipe.evaluation.' + key] ?? config['agent.evaluation_cfg.' + key];
    const criterion = key => report ? report.criteria?.[key] : config['recovery_recipe.success_criteria.' + key];
    const seeds = saved('seeds');
    const rules = `<section class="section-panel environment-panel"><div class="environment-heading"><h2>${report ? '本次评估设置' : '本记录保存的评估设置'}</h2></div><dl class="environment-facts">
        ${fact('并行测试环境数', number(saved('num_envs'), 0))}${fact('随机种子', Array.isArray(seeds) ? seeds.join('、') : '未保存')}
        ${fact('恢复限时（s）', number(saved('timeout_s'), 2))}${fact('恢复后观察时间（s）', number(saved('follow_s'), 2))}
        ${fact('完成条件：最低高度（m）', number(criterion('up_z'), 4))}${fact('完成条件：最大倾角（°）', number(criterion('up_tilt_deg'), 2))}
        ${fact('完成条件：连续保持时间（s）', number(criterion('hold_s'), 2))}</dl>
        <p class="environment-note">${report ? esc(`${report.action_mode === 'deterministic' ? '使用确定性动作' : '动作模式未保存'}；观测噪声${report.observation_noise === true ? '开启' : report.observation_noise === false ? '关闭' : '未保存'}；额外推扰${report.extra_pushes === true ? '开启' : report.extra_pushes === false ? '关闭' : '未保存'}。数据来源：evaluations/${report.filename}；设置和结果均来自这一次评估报告。`) : '使用确定性动作，保留正常观测噪声与域随机化，不追加外部推扰。数据来源：所选记录的独立评估日志；悬停单项可查看原始 tag 和轮数。'}</p></section>`;
    return heading + summary + recovery + standing + tracking + rules;
}
