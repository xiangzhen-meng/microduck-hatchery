import { esc, compact } from '../components/dom.js';
const main={'env.scene.num_envs':'并行环境','agent.max_iterations':'计划轮数','agent.algorithm.learning_rate':'初始学习率','agent.num_steps_per_env':'Rollout 长度','agent.algorithm.entropy_coef':'熵系数','agent.algorithm.clip_param':'PPO Clip','agent.seed':'随机种子','training.gpu_index':'训练 GPU'};
const common={'agent.algorithm.gamma':'Gamma','agent.algorithm.lam':'GAE Lambda','agent.algorithm.num_learning_epochs':'更新 Epoch','agent.algorithm.num_mini_batches':'Mini-batch 数','agent.algorithm.desired_kl':'目标 KL','agent.algorithm.schedule':'学习率调度','agent.save_interval':'权重保存间隔','agent.clip_actions':'动作裁剪','env.decimation':'控制分频','env.sim.mujoco.timestep':'物理时间步（s）','agent.actor.hidden_dims':'策略网络','agent.actor.activation':'激活函数'};
const valueText=value=>value==null?'—':Array.isArray(value)?value.join(' → '):typeof value==='object'?JSON.stringify(value):typeof value==='number'?compact(value):String(value);
export function recordParameters(snapshot,job){
    const pending=!snapshot&&job?.source==='web';const values=pending?{...job.requested_config}: {...snapshot?.effective_config};
    if(values['training.gpu_index']==null && job?.gpu_index!=null)values['training.gpu_index']=job.gpu_index;
    const sources=snapshot?.config_sources||{};
    const field=(path,label)=>`<div class="record-field"><span>${label}</span><strong class="mono" data-record-path="${path}" title="${esc(sources[path]|| (path==='training.gpu_index'&&job?'明确启动记录':pending?'已提交，等待初始化':'记录未保存该参数'))}">${esc(valueText(values[path]))}</strong></div>`;
    const frequent=Object.entries(common).filter(([path])=>values[path]!==undefined);
    return `<div class="strip-heading"><div>${pending?'已提交参数':'本次记录参数'}<small>${pending?'等待实际配置写入日志':'来自该记录的配置文件；缺失值显示 —'}</small></div>${snapshot?`<span class="source-pill real">${snapshot.source==='fixture'?'合成样例':'只读 · 日志配置'}</span>`:''}</div><div class="record-field-grid">${Object.entries(main).map(([path,label])=>field(path,label)).join('')}</div><details class="record-more" data-record-section="common"><summary>更多训练参数 · ${frequent.length} 项</summary><div class="record-field-grid more-common">${frequent.length?frequent.map(([path,label])=>field(path,label)).join(''):'<p class="muted">该记录没有保存更多训练参数。</p>'}</div></details>`;
}
export function recordRewards(snapshot){
    const initial=snapshot?.reward_weights||{},current=snapshot?.current_reward_weights||{};
    const measured=new Map((snapshot?.metrics||[]).filter(m=>m.tag.startsWith('Episode_Reward/')).map(m=>[m.tag.slice(15),m]));
    const terms=[...new Set([...Object.keys(initial),...Object.keys(current),...measured.keys()])];
    return `<div class="panel-heading"><h2>本次奖励</h2><span class="muted">初始权重 / 当前权重 / 日志分项</span></div>${terms.length?`<div class="reward-table-wrap"><table class="reward-table"><thead><tr><th>奖励项</th><th>保存的初始权重</th><th>实时权重</th><th>日志加权值</th></tr></thead><tbody>${terms.map(name=>{const m=measured.get(name);return `<tr><td class="mono">${esc(name)}</td><td class="mono">${esc(valueText(initial[name]))}</td><td class="mono" title="RewardWeight/${esc(name)}；没有记录时显示 —">${esc(valueText(current[name]))}</td><td class="mono ${m?.value<0?'negative':'positive'}" title="${esc(m?.tag||'未记录')}">${esc(valueText(m?.quality==='valid'?m.value:null))}</td></tr>`;}).join('')}</tbody></table></div>`:'<p class="muted record-empty">该记录尚未保存奖励配置或奖励指标。</p>'}`;
}
