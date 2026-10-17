import { state } from '../state.js';
import { esc } from '../components/dom.js';
import { icon } from '../components/icons.js';
import { fieldInput } from '../components/forms.js';
import { queueProgress } from '../components/training-speed.js';
const labels={queued:'排队中',starting:'启动中',running:'训练中',stopping:'停止中',completed:'已完成',stopped:'已停止',failed:'失败',cancelled:'已取消'};
const duration=seconds=>seconds==null?'采样中':seconds<60?`${Math.ceil(seconds)} 秒`:`${Math.floor(seconds/3600)} 小时 ${Math.ceil(seconds%3600/60)} 分`;
export function queuePanel(){return `<section class="section-panel training-queue"><div class="queue-heading"><div><h2>训练队列 <small id="queue-count"></small></h2><p class="muted">点击任务查看它的记录与参数</p></div><button class="link-button" data-training="refresh">${icon('reset')}刷新</button></div><div id="training-queue-content" role="status">正在识别训练任务…</div></section>`;}
export function queueRows(){
    const host=document.querySelector('#training-queue-content');if(!host)return;
    const jobs=state.trainingJobs||[];
    const count=document.querySelector('#queue-count');if(count)count.textContent=jobs.filter(j=>!['completed','failed','stopped','cancelled'].includes(j.status)).length+' 个进行中';
    if(state.trainingError){host.innerHTML=`<p class="form-error">${esc(state.trainingError)}</p>`;return;}
    if(!jobs.length){host.innerHTML='<p class="queue-empty">当前没有训练任务。到「下一次实验」设置参数并启动。</p>';return;}
    const previous=host.querySelector('.queue-table-wrap'),left=previous?.scrollLeft||0,top=previous?.scrollTop||0;
    host.innerHTML=`<div class="queue-table-wrap"><table class="queue-table"><thead><tr><th>任务 / 策略</th><th>GPU</th><th>状态</th><th>本次进度 / 速度</th><th>预计结束</th><th></th></tr></thead><tbody>${jobs.map(j=>{
        const p=j.progress||{};
        const end=p.estimated_end_at;const terminal=['completed','failed','stopped','cancelled'].includes(j.status);
        return `<tr data-training="select" data-job="${esc(j.job_id)}" class="${state.selectedJob===j.job_id?'selected':''}"><td><button class="queue-select" data-training="select" data-job="${esc(j.job_id)}"><strong>${esc(j.policy_name||j.task_id||'未记录任务')}</strong><small>${esc(j.workspace_name)} · ${esc(j.task_id||'任务未记录')}</small></button></td><td class="mono">${esc(j.gpu_index??'—')}<small>PID ${esc(j.pid??'—')}</small></td><td><span class="job-status ${esc(j.status)}">${esc(labels[j.status]||j.status)}</span><small>${j.source==='external'?'外部进程 · 只读':esc(j.message||'')}</small></td><td>${queueProgress(j)}</td><td>${terminal?'—':end?new Date(end*1000).toLocaleString('zh-CN',{hour12:false}):duration(p.eta_seconds)}<small>${!terminal&&end?'估算，随迭代耗时更新':''}</small></td><td class="queue-actions">${j.source==='external'&&!j.run_id?`<button class="link-button" data-training="bind" data-job="${esc(j.job_id)}">关联日志</button>`:''}${j.source==='web'?`<button class="link-button" data-training="log" data-job="${esc(j.job_id)}">日志</button>`:''}${j.can_stop?`<button class="link-button negative" data-training="stop" data-job="${esc(j.job_id)}">${j.status==='queued'?'取消':'停止'}</button>`:''}</td></tr>`;
    }).join('')}</tbody></table></div>`;
    const wrap=host.querySelector('.queue-table-wrap');wrap.scrollLeft=left;wrap.scrollTop=top;
}
export function launchPanel(){
    const fields=state.config.fields.filter(f=>['agent.run_name','agent.max_iterations'].includes(f.path));
    return `<section class="section-panel training-launch"><div class="panel-heading"><div><h2>启动训练</h2><p class="panel-sub">新训练 · 从当前任务配置开始，应用下方修改 · 保存 TensorBoard 与 .pt</p></div><button class="button primary" data-training="start" id="start-training">${icon('play')}开始训练</button></div><div class="launch-grid">${fields.map(f=>fieldInput(f,state.overrides)).join('')}<div class="field"><label for="training-gpu">GPU 位置</label><select id="training-gpu"><option value="">正在读取 GPU…</option></select><small id="training-device-note" class="muted"></small></div></div><p id="training-launch-status" class="muted" role="status"></p></section>`;
}
export function deviceOptions(){
    const el=document.querySelector('#training-gpu');if(!el)return;
    const devices=state.trainingDevices?.devices||[];
    el.innerHTML='<option value="">明确选择 GPU</option>'+devices.map(d=>`<option value="${d.index}" data-description="${esc(d.name)} · 显存 ${d.memory_used_mb} / ${d.memory_total_mb} MiB · 利用率 ${d.utilization_percent}%">GPU ${d.index} · ${esc(d.name)}</option>`).join('');
    el.value=state.trainingGpu==null?'':String(state.trainingGpu);
    const enabled=!!state.workspace?.capabilities.can_execute_training&&state.trainingDevices?.training_enabled;
    el.disabled=!enabled;
    const button=document.querySelector('#start-training');button.disabled=!enabled||state.trainingStarting||state.trainingGpu==null||!devices.some(d=>d.index===state.trainingGpu);
    const note=document.querySelector('#training-device-note');note.textContent=state.trainingDevices?.notice||'物理 GPU 编号；启动后映射为 cuda:0';
    document.querySelector('#training-launch-status').textContent=state.trainingStarting?'正在提交训练…':state.workspace?.source==='fixture'?'示例工作区仅用于演示，请选择自己的工作区。':!enabled?'服务未开启训练启动。':state.trainingGpu==null?'先选择 GPU，再启动；同一 GPU 的 Web 任务按顺序执行。':'点击开始训练会提交下方全部参数；离开页面不会停止训练。';
}
