import { state } from '../state.js';
import { esc, number, compact } from '../components/dom.js';
import { icon } from '../components/icons.js';
import { fieldInput } from '../components/forms.js';
import { chart } from '../components/chart.js';
import { changeIndicator, updateChangeIndicators } from '../components/changes.js';
import { taskOptions } from '../components/task-options.js';
import { metricValue as metric, metricSource, sourceNotice, matchesTask, measured } from '../components/provenance.js';
import { survivalSummary } from '../components/survival.js';
import { queuePanel, launchPanel } from './training.js';
import { recordParameters, recordRewards } from './record-parameters.js';
import { overviewTabs, updateEnvironment } from './environment.js';
const fieldValue = p => state.overrides[p] ?? state.config?.fields.find(f => f.path === p)?.default_value;
function logSize(bytes) {
    const units = ['B', 'KB', 'MB', 'GB', 'TB'];
    let unit = 0, value = bytes;
    while (value >= 1000 && unit < units.length - 1) { value /= 1000; unit++; }
    return number(value, unit && value < 100 ? 1 : 0) + ' ' + units[unit];
}
export function heading(title, description) { return `<div class="page-heading"><div><span class="eyebrow">EXPERIMENT WORKSPACE</span><h1>${esc(title)}</h1><p class="page-description">${esc(description)}</p></div><div class="heading-actions"><button class="button secondary" data-action="tensorboard">${icon('external')} TensorBoard</button>${state.view === 'drafts' ? `<button class="button primary" data-action="save-draft">${icon('save')}保存下一次配置</button>` : `<button class="button primary" data-nav="drafts">${icon('sliders')}下一次实验</button>`}</div></div>`; }
function experiment() { const cfg = state.config || {task_id:state.selectedTask||'',source:'workspace'}; const drafts=state.view==='drafts'; return `<section class="section-panel"><div class="experiment-head"><div class="experiment-left"><div class="experiment-mark">${icon('activity')}</div><div><div class="experiment-title"><label class="sr-only" for="task-select">训练任务</label><select id="task-select">${taskOptions(cfg.task_id)}</select><span class="source-pill ${cfg.source === 'fixture' ? '' : 'real'}">${drafts ? (cfg.source === 'fixture' ? '样例配置' : '任务当前配置') : '所选记录'}</span></div><div class="task-id mono">${esc(cfg.task_id)}</div><div id="unknown-run-count" class="muted"></div></div></div><label class="sr-only" for="run-select">训练记录</label><select id="run-select" class="run-switch" ${state.runs.length ? '' : 'disabled'}>${state.runs.length ? state.runs.map(r => `<option data-description="${esc(r.run_path)}" value="${esc(r.run_id)}" ${r.run_id === state.run?.run_id ? 'selected' : ''}>${esc(r.title)}</option>`).join('') : '<option>没有训练记录</option>'}</select></div><div class="experiment-meta"><span>日志策略<strong id="policy-name">—</strong><small id="log-size" class="log-size" hidden></small></span><i class="meta-divider"></i><span>${drafts?'任务算法':'记录算法'}<strong id="record-algorithm">${drafts?esc(cfg.algorithm):'—'}</strong></span><i class="meta-divider"></i><span>${drafts?'任务网络':'记录网络'}<strong class="mono" id="record-network">${drafts?esc(cfg.network):'—'}</strong></span></div><div class="progress-section"><span class="progress-text">本次完成 <strong class="mono" id="progress-numbers">— / —</strong><span class="muted">轮</span></span><div class="progress-bar" role="progressbar" aria-label="本次训练进度" id="progress-track"><div id="progress-fill" class="progress-fill" style="width:0%"></div></div><span class="progress-end"><span id="run-state">等待数据</span> · <span id="raw-iteration">iteration —</span></span></div></section>`; }
function fields() { const visible = state.config.fields.filter(f => !f.advanced && !['agent.run_name', 'agent.max_iterations'].includes(f.path)); const advanced = state.config.fields.filter(f => f.advanced); return `<section class="section-panel config-strip"><div class="strip-heading"><div>常用超参数<small>当前训练配置 → 下次草稿 · 标识改动</small></div><button class="link-button" data-training="reload-config">${icon('reset')}重新读取任务配置</button><button class="link-button" data-action="toggle-advanced" aria-expanded="false">更多参数 ${icon('chevron')}</button></div><p class="source-notice config-origin">${esc(state.config.source === 'fixture' ? '明确标记的样例配置，仅用于 UI 演示。' : state.config.source_notice)}</p><div class="field-grid">${visible.map(f => fieldInput(f, state.overrides)).join('')}</div><div class="advanced-fields field-grid" id="advanced-fields" hidden>${advanced.map(f => fieldInput(f, state.overrides)).join('')}</div></section>`; }
function metrics() { const cards = [['总奖励', 'reward', 'activity', '与主任务分项一起观察'], ['平均存活时长', 'error', 'clock', '来自该记录的平均回合长度'], ['实际学习率', 'lr', 'sliders', '来自日志，与初始值分开'], ['采样吞吐（环境步/s）', 'fps', 'activity', '来自当前记录的采样日志']]; return `<div class="metric-grid">${cards.map(([title, id, ico, sub]) => `<div class="metric-card"><div class="metric-label"><span id="label-${id}">${title}</span>${icon(ico)}</div><div class="metric-value" id="metric-${id}">—</div><div class="metric-sub" id="sub-${id}">${sub}</div></div>`).join('')}</div>`; }
function trends() { return `<div class="content-grid"><section class="section-panel"><div class="panel-heading"><div><h2>奖励近期趋势</h2><p class="panel-sub">快速判断变化方向，详细分析继续到 TensorBoard</p></div><button class="icon-button" data-action="pause" id="pause-button" aria-label="暂停显示" title="暂停显示">${icon('pause')}</button></div><div class="chart-wrap" id="reward-chart">${chart([])}</div><div class="chart-legend"><span><i class="legend-line"></i>总奖励 · 原始记录</span><span id="chart-info">Iteration / —</span></div></section><aside class="observation-panel"><div class="observation-heading"><span>本次实验观察</span>${icon('spark')}</div><div class="observation-kicker">CONTEXT BEFORE THE NEXT DECISION</div><ul class="observations" id="observations"></ul><div class="observation-footer">${icon('info')}观察提供依据，最终判断由你来做。</div></aside></div>`; }
function rewards() { return `<section class="section-panel reward-panel"><div class="panel-heading"><div class="reward-head"><h2>奖励配置</h2><small>${state.config.rewards.length} TERMS</small></div><button class="link-button" data-action="reset-rewards">${icon('reset')}恢复奖励默认</button></div><div class="reward-table-wrap"><table class="reward-table"><thead><tr><th>奖励项</th><th>分类</th><th>下次权重</th><th>日志加权值</th><th>参数与课程</th></tr></thead><tbody>${state.config.rewards.map(r => { const path = 'env.rewards.' + r.name + '.weight'; return `<tr><td><span class="reward-title">${esc(r.label)}</span><span class="reward-code mono">${esc(r.name)}</span></td><td><span class="group-tag ${r.group === '正则' ? 'regular' : ''}">${esc(r.group)}</span></td><td><label class="sr-only" for="w-${esc(r.name)}">${esc(r.label)}下次权重</label><input id="w-${esc(r.name)}" data-path="${esc(path)}" title="任务当前配置：${esc(path)} = ${esc(r.weight)}" class="weight-input ${path in state.overrides ? 'modified' : ''}" type="number" step="any" required value="${esc(state.invalidInputs[path] ?? state.overrides[path] ?? r.weight)}">${changeIndicator(path)}</td><td><span class="reward-value" data-reward-value="${esc(r.name)}">—</span><div class="reward-value-bar"><i data-reward-bar="${esc(r.name)}" style="width:0%"></i></div></td><td><button class="link-button reward-detail-button" data-action="reward-detail" data-reward="${esc(r.name)}">${r.scheduled ? '课程管理' : Object.keys(r.params).length ? '查看参数' : '查看来源'}${icon('external')}</button></td></tr>`; }).join('')}</tbody></table></div><div class="table-note">${icon('info')}编辑只用于下一次实验；权重来自所选任务注册配置；日志分项只显示相同任务 ID 的 Episode_Reward/&lt;name&gt;，缺失时显示 —。</div></section>`; }
export function diff() {
    const items = Object.entries(state.overrides);
    const el = document.querySelector('#diff-content');
    if (!el)
        return;
    updateChangeIndicators();
    el.innerHTML = items.length ? items.map(([path, value]) => {
        const field = state.config.fields.find(f => f.path === path);
        let original = field?.default_value;
        let label = field?.label;
        if (!field) {
            const parts = path.split('.'), r = state.config.rewards.find(r => r.name === parts[2]);
            original = parts[3] === 'weight' ? r?.weight : r?.params[parts[4]];
            label = (r?.label || parts[2]) + ' · ' + (parts[3] === 'weight' ? '权重' : parts[4]);
        }
        return `<div class="diff-row"><span>${esc(label)}</span><code>${esc(compact(original))}</code>${icon('arrow')}<code class="positive">${esc(compact(value))}</code></div>`;
    }).join('') : '<p class="diff-empty">尚未修改配置。调整上方参数后，差异会在这里显示。</p>';
    const count = document.querySelector('#draft-count');
    count.textContent = items.length;
    count.hidden = !items.length;
    const label = document.querySelector('#diff-count');
    if (label)
        label.textContent = items.length + ' 项修改';
}
function nextExperiment() { const fields = []; return `<div class="bottom-grid" id="draft-section"><section class="section-panel"><div class="panel-heading"><h2>下一次实验</h2><span class="muted small" id="diff-count" style="font-size:10px">0 项修改</span></div><div class="field-grid" style="grid-template-columns:1.5fr 1fr;padding-top:0">${fields.map(f => fieldInput(f, state.overrides)).join('')}</div><div class="draft-details"><small class="muted" style="font-size:9px">任务默认 → 下次配置</small><div id="diff-content"></div></div><div class="draft-mini-actions"><span id="saved-indicator">草稿保存在训练台，不改训练源码</span><button class="link-button" data-action="export">导出配置 ${icon('external')}</button></div></section><section class="section-panel"><div class="panel-heading"><h2>这次调整的理由</h2>${icon('brain')}</div><textarea class="notes-area" id="notes" placeholder="例如：主任务奖励仍在上升，但动作略有抖动。下一次只调整平滑项，保持其余参数不变。">${esc(state.notes)}</textarea><div class="draft-mini-actions"><span>记录假设和观察，回头比较时更有依据。</span><button class="link-button" data-action="inherit-run">沿用本次参数 ${icon('copy')}</button></div></section></div>`; }
export function renderOverview() {
    const drafts = state.view === 'drafts';
    if (drafts && !state.config) return;
    if (drafts && state.metricsLoading && state.run?.task_id===state.config.task_id && !state.config.editorBase) {
        document.querySelector('#view').innerHTML=heading('准备下一次实验','正在带入当前任务配置，无需重新填写全部参数。')+experiment()+'<section class="section-panel discovery-panel"><p role="status">正在读取本任务已保存的训练配置…</p></section>';return;
    }
    document.querySelector('#view').innerHTML = heading(drafts ? '准备下一次实验' : '训练总览', drafts ? '设置参数，保存假设，直接启动原生训练。' : '点击队列中的任务，查看对应记录的参数与实时进度。') + (drafts ? experiment() + launchPanel() + fields() + rewards() + nextExperiment() : queuePanel() + experiment() + overviewTabs() + `<div id="overview-panel-summary" class="overview-tab-panel" role="tabpanel" aria-labelledby="overview-tab-summary" ${!state.overviewTab || state.overviewTab==='summary'?'':'hidden'}><div id="overview-course-stage"></div><section class="section-panel config-strip" id="record-parameters"></section>` + metrics() + '<div id="metric-source-wrap"></div>' + trends() + '<section class="section-panel reward-panel" id="record-rewards"></section></div>' + `<div id="overview-panel-environment" class="overview-tab-panel" role="tabpanel" aria-labelledby="overview-tab-environment" ${state.overviewTab==='environment'?'':'hidden'}></div>` + `<div id="overview-panel-evaluation" class="overview-tab-panel" role="tabpanel" aria-labelledby="overview-tab-evaluation" ${state.overviewTab==='evaluation'?'':'hidden'}></div>`);
    if (drafts) diff();
    updateSnapshot();
}
export function updateSnapshot() {
    if (state.paused || !['overview', 'drafts'].includes(state.view)) return;
    updateEnvironment();
    const s = state.snapshot?.workspace_id === state.workspace?.workspace_id && state.snapshot?.run_id === state.run?.run_id && (!state.run?.task_id || state.snapshot.task_id === state.run.task_id) ? state.snapshot : null;
    const job=state.view==='overview' ? (state.trainingJobs||[]).find(j=>j.job_id===state.selectedJob) : null;
    const size=document.querySelector('#log-size');
    if (size) {
        const bytes=s?.log_size_bytes ?? state.run?.log_size_bytes;
        const count=s?.log_file_count ?? state.run?.log_file_count;
        size.hidden=!Number.isFinite(bytes) || bytes<0 || count===0;
        size.textContent=size.hidden ? '' : logSize(bytes);
        size.title=size.hidden ? '' : `TensorBoard 日志 · ${Number.isInteger(count) ? number(count,0)+' 个文件 · ' : ''}${number(bytes,0)} 字节`;
    }
    const parameters=document.querySelector('#record-parameters');
    if (parameters) {
        const expanded=Array.from(parameters.querySelectorAll('details[open]')).map(d=>d.dataset.recordSection);
        parameters.innerHTML=recordParameters(s,job);
        for (const name of expanded) parameters.querySelector(`[data-record-section="${name}"]`)?.setAttribute('open','');
    }
    const rewardHost=document.querySelector('#record-rewards');
    if (rewardHost) rewardHost.innerHTML=recordRewards(s);
    if (state.view === 'overview') {
        const values=s?.effective_config||{};
        document.querySelector('#record-algorithm').textContent=values['agent.algorithm.class_name']||'—';
        document.querySelector('#record-network').textContent=Array.isArray(values['agent.actor.hidden_dims']) ? values['agent.actor.hidden_dims'].join(' → ')+' · '+(values['agent.actor.activation']||'—') : '—';
    }
    const source = document.querySelector('#metric-source-wrap');
    if (source) source.innerHTML = sourceNotice(s);
    if (!s) {
        const message = state.metricsError || (state.metricsLoading ? '正在读取该记录的日志…' : job ? ({queued:'排队中，尚无训练日志',starting:'启动中，尚无训练日志',running:'等待关联的训练记录'}[job.status]||job.message) : '请选择训练记录；不使用任务默认值填充');
        for (const selector of ['#policy-name', '#progress-numbers', '#raw-iteration', '#metric-reward', '#metric-error', '#metric-lr', '#metric-fps', '[data-reward-value]'])
            document.querySelectorAll(selector).forEach(el => { el.textContent = '—'; el.removeAttribute('title'); });
        document.querySelector('#last-data-time').textContent = '尚无该任务指标';
        const status = document.querySelector('#run-state');
        if (status) status.textContent = message;
        const fill = document.querySelector('#progress-fill');
        if (fill) fill.style.width = '0%';
        document.querySelectorAll('[data-reward-bar]').forEach(el => el.style.width = '0%');
        const graph = document.querySelector('#reward-chart');
        if (graph) graph.innerHTML = chart([]);
        const obs = document.querySelector('#observations');
        if (obs) obs.innerHTML = `<li>${esc(message)}</li>`;
        if(job){document.querySelector('#policy-name').textContent=job.policy_name||'未记录';document.querySelector('#progress-numbers').textContent=number(job.progress?.completed_this_run,0)+' / '+number(job.progress?.planned_this_run??job.planned_iterations,0);}
        return;
    }
    const time = document.querySelector('#last-data-time');
    if (time)
        time.textContent = s.last_metric_at ? '数据 ' + new Date(s.last_metric_at).toLocaleString('zh-CN', { hour12: false }) : '尚无指标';
    const policy = document.querySelector('#policy-name');
    if (!policy)
        return;
    policy.textContent = s.policy_name || '未记录';
    const it = s.iteration;
    document.querySelector('#progress-numbers').textContent = number(it.completed_this_run, 0) + ' / ' + number(it.planned_this_run, 0);
    document.querySelector('#progress-fill').style.width = (it.planned_this_run && it.completed_this_run !== null ? Math.min(100, it.completed_this_run / it.planned_this_run * 100) : 0) + '%';
    const track = document.querySelector('#progress-track');
    track.setAttribute('aria-valuemin', '0');
    track.setAttribute('aria-valuemax', it.planned_this_run || 100);
    track.setAttribute('aria-valuenow', it.completed_this_run || 0);
    document.querySelector('#raw-iteration').textContent = 'iteration ' + number(it.raw_index, 0);
    const statuses = { running: '进行中', completed: '已完成', unknown: '状态未记录', starting: '启动中', failed: '失败', stopped: '已停止' };
    document.querySelector('#run-state').textContent = (s.source === 'fixture' ? '样例 · ' : '') + (statuses[s.run_state] || '未知');
    const survival=survivalSummary(s);
    const values = { reward: measured(metric(s, 'Train/mean_reward')), error: survival.value, lr: metric(s, 'Loss/learning_rate') === null ? '—' : metric(s, 'Loss/learning_rate').toExponential(2), fps: metric(s, 'Perf/total_fps') === null ? '—' : number(metric(s, 'Perf/total_fps') / 1000, 1) + 'k' };
    for (const [key, value] of Object.entries(values)) {
        const el = document.querySelector('#metric-' + key);
        if (el) {
            el.textContent = value;
            const tags = { reward: 'Train/mean_reward', error: 'Train/mean_episode_length', lr: 'Loss/learning_rate', fps: 'Perf/total_fps' };
            el.title = key==='error'?survival.tooltip:metricSource(s, tags[key]);
        }
    }
    const errorLabel=document.querySelector('#label-error');
    if(errorLabel)errorLabel.textContent=survival.label;
    const errorSub=document.querySelector('#sub-error');
    if(errorSub)errorSub.textContent=survival.sub;
    const chartEl = document.querySelector('#reward-chart');
    if (chartEl)
        chartEl.innerHTML = chart(s.history);
    const info = document.querySelector('#chart-info');
    if (info)
        info.textContent = (s.source === 'fixture' ? '样例' : 'TensorBoard 保留点') + ' / ' + s.history.length + ' 个点';
    const obs = document.querySelector('#observations');
    if (obs)
        obs.innerHTML = s.observations.map((text, i) => `<li><span class="ob-number">0${i + 1}</span><span>${esc(text)}</span></li>`).join('');
    for (const r of state.view === 'drafts' ? state.config.rewards : []) {
        const el = document.querySelector(`[data-reward-value="${CSS.escape(r.name)}"]`);
        const value = metric(s, 'Episode_Reward/' + r.name);
        if (el) {
            el.textContent = measured(value);
            el.title = metricSource(s, 'Episode_Reward/' + r.name);
            el.className = 'reward-value ' + (value === null ? 'muted' : value < 0 ? 'negative' : 'positive');
        }
        const bar = document.querySelector(`[data-reward-bar="${CSS.escape(r.name)}"]`);
        if (bar)
            bar.style.width = value === null ? '0%' : Math.min(100, Math.abs(value) / 2 * 100) + '%';
    }
}
