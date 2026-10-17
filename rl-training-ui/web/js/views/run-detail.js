import { state } from '../state.js';
import { api } from '../api.js';
import { esc, number, compact } from '../components/dom.js';
import { icon } from '../components/icons.js';
import { metricValue, metricSource, measured } from '../components/provenance.js';
import { survivalSummary } from '../components/survival.js';
import { courseState } from '../components/environment-data.js';

const settings = [
    ['env.scene.num_envs','并行环境'], ['agent.max_iterations','计划轮数'],
    ['agent.num_steps_per_env','Rollout 长度'], ['agent.algorithm.learning_rate','初始学习率'],
    ['agent.algorithm.entropy_coef','熵系数'], ['agent.algorithm.clip_param','PPO Clip'],
    ['agent.seed','随机种子'], ['env.episode_length_s','回合时长（s）'],
];
const comparisonFields = [...settings,
    ['agent.actor.hidden_dims','策略网络'], ['agent.actor.activation','激活函数'],
    ['agent.algorithm.schedule','学习率调度'], ['agent.save_interval','权重保存间隔'],
    ['env.events.push_robot.params.quiet_tail_s','末段静默（s）'],
    ['initialization.initial_episode_length_randomization','初始回合进度随机化'],
];
const statuses = {running:'训练中',completed:'已完成',stopped:'已停止',failed:'失败',starting:'启动中',unknown:'状态未记录'};
let generation = 0;
const format = value => value === undefined ? '未保存' : value === null ? '未设置' :
    typeof value === 'boolean' ? (value ? '开启' : '关闭') : Array.isArray(value) ? value.map(format).join(' → ') :
    typeof value === 'object' ? JSON.stringify(value) : typeof value === 'number' ? compact(value) : String(value);
const date = value => value ? new Date(typeof value === 'number' ? value*1000 : value).toLocaleString('zh-CN',{hour12:false}) : '未记录';
function snapshotForRun() {
    const s=state.snapshot,run=state.run;
    return s && s.workspace_id===state.workspace?.workspace_id && s.run_id===run?.run_id && (!run.task_id || s.task_id===run.task_id) ? s : null;
}
function current(version,wid,rid) {
    return generation===version && state.view==='run-detail' && state.workspace?.workspace_id===wid && state.run?.run_id===rid;
}
function fact(label,value,title='') {
    return `<div><dt>${esc(label)}</dt><dd title="${esc(title)}">${esc(value)}</dd></div>`;
}
function origin(snapshot) {
    const values=snapshot?.effective_config || {},mode=values['initialization.mode'];
    const modes={random:'从头训练',ppo_stage_resume:'恢复 PPO 与课程阶段',resume:'续训'};
    const parent=state.allRuns.find(r=>r.run_id===values['initialization.parent_run_id'] && r.task_id===state.run.task_id);
    const checkpoint=values['initialization.checkpoint'];
    const items=[fact('初始化',mode ? modes[mode]||mode : '未保存'),fact('起始 iteration',number(snapshot?.iteration?.start_index,0))];
    if(checkpoint)items.push(fact('来源权重',checkpoint.split('/').at(-1),checkpoint));
    if(values['initialization.optimizer'])items.push(fact('优化器状态',values['initialization.optimizer']==='loaded'?'已恢复':values['initialization.optimizer']));
    if(values['initialization.partial_success_window'])items.push(fact('成功率统计窗口',values['initialization.partial_success_window']==='restart with new completed episodes'?'从新回合重新累计':values['initialization.partial_success_window']));
    return `<section class="section-panel archive-panel"><div class="archive-heading"><h2>初始化与续训来源</h2>${parent?`<button class="link-button" data-action="open-run" data-run="${esc(parent.run_id)}">查看来源记录 ${icon('arrow')}</button>`:''}</div><dl class="archive-facts archive-lineage">${items.join('')}</dl></section>`;
}
async function checkpoints(version,wid,rid) {
    const host=document.querySelector('#archive-checkpoints');if(!host)return;
    host.innerHTML='<p class="muted" role="status">正在读取保存的 .pt…</p>';
    if(state.run.source==='fixture'){host.innerHTML='<p class="muted">样例记录没有真实 .pt 文件。</p>';return;}
    try {
        const data=await api.request(api.workspace(wid,`/runs/${encodeURIComponent(rid)}/checkpoints`),'GET',undefined,'record-checkpoints');
        if(!current(version,wid,rid) || data.run_id!==rid)return;
        const items=data.checkpoints || [];
        document.querySelector('#archive-checkpoint-count').textContent=`${items.length} 个 .pt`;
        host.innerHTML=items.length ? `<div class="archive-table-wrap checkpoint-inventory"><table class="archive-table"><thead><tr><th>权重文件</th><th>iteration</th><th>大小（MiB）</th><th>文件时间</th><th></th></tr></thead><tbody>${items.map(c=>`<tr><td class="mono">${esc(c.filename)}</td><td class="mono">${esc(number(c.iteration,0))}</td><td class="mono">${esc(number(c.size_bytes/1024/1024,2))}</td><td>${esc(date(c.modified_at))}</td><td><button class="link-button" data-action="visualize-run" data-run="${esc(rid)}" data-checkpoint="${esc(c.checkpoint_id)}" ${c.ready?'':'disabled'}>${c.ready?'测试这个权重':'暂不可加载'}</button></td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">这条记录未找到保存的 .pt。</p>';
        if(data.notice)host.insertAdjacentHTML('beforeend',`<p class="muted small">${esc(data.notice)}</p>`);
    } catch(error) {
        if(current(version,wid,rid) && error.name!=='AbortError')host.innerHTML=`<p class="form-error" role="status">${esc(error.message)}</p>`;
    }
}
async function compare(snapshot,baselineId,version,wid,rid) {
    api.cancel('record-comparison');
    const host=document.querySelector('#archive-comparison');
    if(!host)return;
    if(!baselineId){host.innerHTML='<p class="muted">选择同任务记录，比较保存的关键参数和最后结果。</p>';return;}
    const baseline=state.allRuns.find(r=>r.run_id===baselineId && r.run_id!==rid && r.task_id===state.run?.task_id);
    if(!baseline || !snapshot || !state.run.task_id)return;
    host.innerHTML='<p class="muted" role="status">正在读取对比记录…</p>';
    try {
        const other=await api.request(api.workspace(wid,`/runs/${encodeURIComponent(baselineId)}/snapshot`),'GET',undefined,'record-comparison');
        if(!current(version,wid,rid) || document.querySelector('#archive-compare-select')?.value!==baselineId)return;
        if(other.workspace_id!==wid || other.run_id!==baselineId || other.task_id!==snapshot.task_id)throw Error('对比记录的任务或来源不一致');
        const before=other.effective_config || {},after=snapshot.effective_config || {};
        const changes=comparisonFields.filter(([path])=>JSON.stringify(before[path])!==JSON.stringify(after[path]));
        const rows=changes.map(([path,label])=>[label,format(before[path]),format(after[path])]);
        const reward=s=>measured(metricValue(s,'Train/mean_reward'));
        const life=s=>survivalSummary(s);
        rows.unshift(['最后总奖励',reward(other),reward(snapshot)]);
        if(life(other).label===life(snapshot).label)rows.splice(1,0,[life(snapshot).label,life(other).value,life(snapshot).value]);
        host.innerHTML=`<p class="muted small">与 ${esc(baseline.title)} 对比 · ${changes.length} 项关键参数不同。结果取各自最后一轮，课程与条件可在训练总览核对。</p><div class="archive-table-wrap"><table class="archive-table"><thead><tr><th>内容</th><th>对比记录</th><th>本条记录</th></tr></thead><tbody>${rows.map(([label,a,b])=>`<tr><td>${esc(label)}</td><td class="mono">${esc(a)}</td><td class="mono">${esc(b)}</td></tr>`).join('')}</tbody></table></div>`;
    } catch(error) {
        if(current(version,wid,rid) && error.name!=='AbortError')host.innerHTML=`<p class="form-error" role="status">${esc(error.message)}</p>`;
    }
}
export function renderRunDetail() {
    const version=++generation,run=state.run,wid=state.workspace?.workspace_id;
    api.cancel('record-comparison');
    if(!run){document.querySelector('#view').innerHTML='<div class="empty-view"><h2>请选择实验记录</h2><button class="button secondary" data-nav="history">返回实验记录</button></div>';return;}
    const snapshot=snapshotForRun(),values=snapshot?.effective_config || {};
    const related=run.task_id ? state.allRuns.filter(r=>r.run_id!==run.run_id && r.task_id===run.task_id && !r.removed) : [];
    const parent=values['initialization.parent_run_id'];
    const baseline=related.some(r=>r.run_id===parent)?parent:'';
    const life=survivalSummary(snapshot);
    const courses=(snapshot?.environment?.curricula || []).map(c=>c.label+' · '+courseState(c,snapshot).label).join('；');
    const completed=number(snapshot?.iteration?.completed_this_run,0)+' / '+number(snapshot?.iteration?.planned_this_run,0);
    const network=Array.isArray(values['agent.actor.hidden_dims'])?values['agent.actor.hidden_dims'].join(' → ')+' · '+(values['agent.actor.activation'] || '未保存'):'未保存';
    const status=state.metricsError || (state.metricsLoading?'正在读取这条记录…':!snapshot?'这条记录未采集可读取的指标':'');
    const source=run.source==='fixture'?'合成样例':statuses[snapshot?.run_state || run.run_state] || '状态未记录';
    document.querySelector('#last-data-time').textContent=snapshot?.last_metric_at?'日志 '+date(snapshot.last_metric_at):'尚无该记录指标';
    document.querySelector('#view').innerHTML=`<div class="page-heading"><div><span class="eyebrow">EXPERIMENT ARCHIVE</span><h1>实验档案</h1><p class="page-description">回看训练结果、核对参数变化、选择保存的权重复测。</p></div><div class="heading-actions"><button class="button secondary" data-action="run-overview" data-run="${esc(run.run_id)}">${icon('activity')}查看训练总览</button>${run.source!=='fixture'?`<button class="button secondary" data-action="visualize-run" data-run="${esc(run.run_id)}">${icon('cube')}策略测试</button>`:''}<button class="button secondary" data-nav="history">返回记录</button></div></div>
    <section class="section-panel archive-panel"><div class="archive-heading"><h2 class="archive-title">${esc(run.title)}</h2><span class="badge ${run.source==='fixture'?'example':'readonly'}">${esc(source)}</span></div><p class="mono muted archive-task">${esc(run.task_id || '任务归属未核实')}</p>${status?`<p class="inline-alert" role="status">${esc(status)}</p>`:''}<dl class="archive-results">${fact('最后总奖励',measured(metricValue(snapshot,'Train/mean_reward')),snapshot?metricSource(snapshot,'Train/mean_reward'):'未采集')}${fact(life.label,life.value,life.tooltip)}${fact('本次完成（轮）',completed)}${fact('最后课程',courses || '未记录')}</dl><details class="archive-source"><summary>记录来源 · 最后日志 ${esc(date(snapshot?.last_metric_at))}</summary><p class="mono">${esc(run.run_path)}</p><p>原始 iteration ${esc(number(snapshot?.iteration?.raw_index,0))} · 任务归属：${esc(({manifest:'原始记录',ui_mapping:'Web 补充登记',fixture:'样例',unknown:'未核实'})[run.task_id_source] || '未核实')}</p>${(snapshot?.observations || []).map(text=>`<p class="muted">${esc(text)}</p>`).join('')}</details></section>
    <section class="section-panel archive-panel"><div class="archive-heading"><h2>保存的训练设置</h2><span class="muted small">来自这条记录</span></div><dl class="archive-facts">${settings.map(([path,label])=>fact(label,format(values[path]),snapshot?.config_sources?.[path] || '未保存')).join('')}${fact('算法',format(values['agent.algorithm.class_name']))}${fact('策略网络',network)}${fact('GPU 可见设备',format(values['runtime.cuda_visible_devices'] ?? values['training.gpu_index']))}</dl></section>
    ${origin(snapshot)}
    <section class="section-panel archive-panel"><div class="archive-heading"><h2>对比同任务记录</h2>${related.length?`<label class="sr-only" for="archive-compare-select">对比记录</label><select id="archive-compare-select"><option value="">选择对比记录</option>${related.map(r=>`<option value="${esc(r.run_id)}" ${r.run_id===baseline?'selected':''}>${esc(r.title)}</option>`).join('')}</select>`:''}</div><div id="archive-comparison"><p class="muted">${related.length?'选择同任务记录，比较关键训练设置和最后结果。':'暂无可对比的同任务记录。'}</p></div></section>
    <section class="section-panel archive-panel"><div class="archive-heading"><h2>保存的模型权重 <small id="archive-checkpoint-count" class="muted"></small></h2><button id="archive-refresh-checkpoints" class="link-button">${icon('reset')}刷新 .pt</button></div><div id="archive-checkpoints"></div></section>`;
    document.querySelector('#archive-refresh-checkpoints').addEventListener('click',()=>void checkpoints(version,wid,run.run_id));
    document.querySelector('#archive-compare-select')?.addEventListener('change',event=>void compare(snapshot,event.target.value,version,wid,run.run_id));
    void checkpoints(version,wid,run.run_id);
    if(baseline && snapshot)void compare(snapshot,baseline,version,wid,run.run_id);
}
