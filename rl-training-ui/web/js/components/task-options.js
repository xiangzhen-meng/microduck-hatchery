import { state } from '../state.js';
import { esc } from './dom.js';
const recordTime = run => typeof run.last_modified === 'number' && Number.isFinite(run.last_modified) ? run.last_modified : null;
export function tasksByRecentRun(tasks, runs) {
    const latest = new Map(), recorded = new Set();
    for (const run of runs) {
        if (!run.task_id || run.removed) continue;
        recorded.add(run.task_id);
        const at = recordTime(run);
        if (at !== null && (!latest.has(run.task_id) || at > latest.get(run.task_id))) latest.set(run.task_id, at);
    }
    return [...tasks].sort((a, b) => {
        const at = latest.get(a.task_id) ?? null, bt = latest.get(b.task_id) ?? null;
        if (at === bt) return Number(recorded.has(b.task_id)) - Number(recorded.has(a.task_id));
        if (at === null) return 1;
        if (bt === null) return -1;
        return bt - at;
    });
}
export function taskOptions(selected, unknown = false) {
    const options = tasksByRecentRun(state.tasks, state.allRuns).map(task => {
        const count = state.allRuns.filter(run => !run.removed && run.task_id === task.task_id).length;
        return `<option data-description="${esc(task.task_id)}" value="${esc(task.task_id)}" ${task.task_id === selected ? 'selected' : ''}>${esc(task.title)} · ${count} 次记录</option>`;
    }).join('');
    return (unknown ? `<option value="">未归类 · 不猜测任务</option>` : '') + options;
}
export function updateRecordSelectors() {
    const tasks = document.querySelector('#task-select');
    if (tasks) {
        const job=state.trainingJobs?.find(j=>j.job_id===state.selectedJob);
        const queue=state.view==='overview'&&state.queueRun;
        const selected=queue ? (state.run?.task_id||job?.task_id||'') : state.config?.task_id||state.selectedTask;
        tasks.innerHTML=taskOptions(selected,queue&&!selected);
        if(queue && selected && !state.tasks.some(t=>t.task_id===selected)) tasks.insertAdjacentHTML('afterbegin',`<option value="${esc(selected)}" selected>${esc(selected)} · 历史任务未注册</option>`);
        if(queue&&!selected) tasks.querySelector('option[value=""]').textContent='该记录任务未归属';
        const id=document.querySelector('.task-id');if(id)id.textContent=selected||'任务 ID 未记录';
    }
    const runs = document.querySelector('#run-select');
    if (runs) {
        if (state.selectedJob && !state.run) { runs.innerHTML='<option>所选队列任务尚无记录</option>'; runs.disabled=true; return; }
        const available=state.queueRun && state.run && !state.runs.some(r=>r.run_id===state.run.run_id) ? [state.run] : state.runs;
        runs.disabled = !available.length;
        runs.innerHTML = available.length ? available.map(run => `<option data-description="${esc(run.run_path)}" value="${esc(run.run_id)}" ${run.run_id === state.run?.run_id ? 'selected' : ''}>${esc(run.title)}</option>`).join('') : '<option>没有训练记录</option>';
    }
    const unknown = document.querySelector('#unknown-run-count');
    if (unknown) {
        const count = state.allRuns.filter(run => !run.task_id).length;
        unknown.textContent = count ? `${count} 条日志未归属任务，只在实验记录中展示。` : '';
    }
}

export function runsForTask(runs, taskId) {
    return taskId ? runs.filter(run => !run.removed && run.task_id === taskId).sort((a, b) => {
        const at = recordTime(a), bt = recordTime(b);
        if (at === bt) return 0;
        if (at === null) return 1;
        if (bt === null) return -1;
        return bt - at;
    }) : [];
}
