import { api } from './api.js';
import { state, closeStream, dirty, resetDraft, change, restoreField, refreshDirty, defaultValue } from './state.js';
import { esc, toast, download, compact } from './components/dom.js';
import { icon, hydrateIcons } from './components/icons.js';
import { fieldInput } from './components/forms.js';
import { renderOverview, updateSnapshot, diff } from './views/overview.js';
import { setOverviewTab } from './views/environment.js';
import { renderHistory } from './views/history.js';
import { renderRunDetail } from './views/run-detail.js';
import { renderWorkspaces } from './views/workspaces.js';
import { updateChangeIndicators } from './components/changes.js';
import { updateRecordSelectors, runsForTask, taskOptions, tasksByRecentRun } from './components/task-options.js';
import { createManagement } from './features/management.js';
import { applyDraftBase, trainingOverrides } from './features/draft-base.js';
import { createTraining } from './features/training.js';
import { createWorkbench } from './features/workbench.js';
import { enhanceSelects } from './components/select.js';
const workbench = createWorkbench();
let workbenchRun;
let drafts = [];
let refreshingRuns = false;
let viewVersion = 0;
const savedDrafts = new Map();
const training=createTraining({validDraft,payload,showJob:showTrainingJob,updateSnapshot,reloadConfig:reloadTrainingConfig});
function connection(text, healthy = true) { const el = document.querySelector('#connection-status'); el.innerHTML = `<span class="tiny-dot" style="background:${healthy ? 'var(--moss)' : 'var(--accent)'}"></span>${esc(text)}`; }
function unbusy() { document.querySelector('#loading').hidden = true; }
function maySwitch() { return !dirty() || confirm('尚有未保存的实验草稿，是否放弃这些修改并切换？'); }
function displayError(error) {
    if (error.name === 'AbortError')
        return;
    unbusy();
    connection('数据源异常', false);
    document.querySelector('#view').innerHTML = `<div class="empty-view"><h2>暂时无法读取数据</h2><p class="form-error">${esc(error.message)}</p><button class="button secondary" data-action="retry">重新读取</button><button class="button primary" data-action="add-workspace">选择其他工作区</button></div>`;
}
function renderWorkspaceSelect() {
    const el = document.querySelector('#workspace-select');
    el.innerHTML = state.workspaces.length ? state.workspaces.map(w => `<option value="${esc(w.workspace_id)}" data-description="${esc(w.repo_path || '明确标记的样例工作区')}">${esc(w.name)}</option>`).join('') : '<option value="">添加你的工作区</option>';
    if (state.workspace)
        el.value = state.workspace.workspace_id;
    el.title = state.workspace?.repo_path || '明确标记的演示工作区';
    enhanceSelects(document.querySelector('.workspace-control'));
}
function empty() { unbusy(); document.querySelector('#view').innerHTML = `<div class="empty-view"><span class="eyebrow">YOUR EXPERIMENT WORKSPACE</span><h2>从你的工作区开始</h2><p>选择服务器上的 MicroDuck 源码和已有训练日志，<br>查看真实任务、配置与实验摘要。</p><button class="button primary" data-action="add-workspace">${icon('plus')}添加工作区</button></div>`; connection('等待工作区', false); }
async function workspace(wid, force = false) {
    if (!force && !maySwitch()) { renderWorkspaceSelect(); return; }
    workbench.unmount();
    api.cancel();
    closeStream();
    resetDraft();
    Object.assign(state, { snapshot: null, config: null, registeredConfig: null, tasks: [], allRuns: [], runInventory: [],
        runs: [], run: null, selectedJob: null, queueRun: false, trainingGpu: null, discovery: null, selectedTask: null, configLoading: true,
        configError: null, metricsLoading: false, metricsError: null });
    state.workspace = state.workspaces.find(w => w.workspace_id === wid);
    if (state.view === 'run-detail') state.view = 'history';
    ++state.runSelection;
    renderWorkspaceSelect();
    const version = ++state.selection;
    if (!state.workspace) { state.configLoading = false; return render(); }
    try { localStorage.setItem('rl-studio-workspace', wid); } catch {}
    connection('读取任务目录', false);
    void render();
    // Record discovery does not depend on importing the task framework.
    const inventory = api.request(api.workspace(wid, '/runs?include_removed=true')).then(runs => {
        if (state.workspace?.workspace_id !== wid) return;
        state.runInventory = runs;
        state.allRuns = runs.filter(r => !r.removed);
        if (state.view === 'history') void render();
    }).catch(e => { if (e.name !== 'AbortError') toast(e.message); });
    try {
        const catalog = await api.request(api.workspace(wid, '/catalog'));
        if (version !== state.selection) return;
        state.tasks = catalog.tasks;
        if (!state.tasks.length) throw new Error('该工作区没有注册任务');
        await inventory;
        state.tasks = tasksByRecentRun(state.tasks, state.allRuns);
        await task(state.tasks[0].task_id, true);
    } catch (e) {
        if (version !== state.selection || e.name === 'AbortError') return;
        state.configLoading = false;
        state.configError = e.message;
        await render();
    }
}
async function task(tid, force = false) {
    if (!force && !maySwitch()) { updateRecordSelectors(); return; }
    state.selectedJob=null;state.queueRun=false;
    const preserveRecord = state.view === 'run-detail';
    if (!preserveRecord) { closeStream(); api.cancel('run'); }
    api.cancel('task');
    resetDraft();
    Object.assign(state, { config: null, registeredConfig: null, trainingGpu: null, runs: [], configLoading: true, configError: null, selectedTask: tid });
    if (!preserveRecord) {
        Object.assign(state, { paused: false, snapshot: null, run: null, metricsLoading: false, metricsError: null });
        ++state.runSelection;
    }
    const version = ++state.selection, wid = state.workspace.workspace_id;
    connection('读取任务默认配置', false);
    void render();
    try {
        const config = await api.request(api.workspace(wid, `/tasks/${encodeURIComponent(tid)}/config`), 'GET', undefined, 'task');
        if (version !== state.selection) return;
        state.config = config;
        state.registeredConfig=structuredClone(config);
        state.configLoading = false;
        state.runs = runsForTask(state.allRuns, tid);
        await render();
        if (['overview', 'drafts'].includes(state.view)) {
            if (state.runs.length) void selectRun(state.runs[0].run_id);
            else connection('该任务暂无记录', false);
        }
    } catch (e) {
        if (version !== state.selection || e.name === 'AbortError') return;
        state.configLoading = false;
        state.configError = e.message;
        await render();
    }
}
async function selectRun(rid, fromQueue = false) {
    if (!fromQueue) {state.selectedJob=null;state.queueRun=false;}
    else state.queueRun=true;
    const run = fromQueue || state.view === 'run-detail' ? state.allRuns.find(r => r.run_id === rid)
        : runsForTask(state.allRuns, state.config?.task_id).find(r => r.run_id === rid);
    if (!run) return;
    closeStream();
    api.cancel('run');
    const version = ++state.runSelection, wid = state.workspace.workspace_id;
    Object.assign(state, { paused: false, run, snapshot: null, metricsLoading: true, metricsError: null });
    connection('读取日志摘要', false);
    if (['overview', 'drafts', 'run-detail'].includes(state.view)) await render();
    try {
        const snapshot = await api.request(api.workspace(wid, `/runs/${encodeURIComponent(rid)}/snapshot`), 'GET', undefined, 'run');
        if (version !== state.runSelection || wid !== state.workspace?.workspace_id) return;
        // A manifest change must never attach metrics to a different task's defaults.
        if (run.task_id && snapshot.task_id !== run.task_id)
            throw new Error('日志任务 ID 与所选任务不一致，请到实验记录核对归属');
        state.snapshot = snapshot;
        state.metricsLoading = false;
        connection(snapshot.source === 'fixture' ? '样例数据' : '日志已读取');
        if (state.view === 'run-detail') { renderRunDetail(); decorate(); }
        else if (state.view==='drafts' && applyDraftBase(snapshot)) await render();
        else updateSnapshot();
        if (state.view !== 'run-detail') subscribe(wid, rid, version, snapshot.cursor);
    } catch (e) {
        if (version !== state.runSelection || e.name === 'AbortError') return;
        state.metricsLoading = false;
        state.metricsError = e.message;
        connection('摘要读取异常', false);
        if (state.view === 'run-detail') { renderRunDetail(); decorate(); }
        else updateSnapshot();
    }
}
async function reloadTrainingConfig() {
    if (!state.config || !maySwitch()) return;
    const wid=state.workspace.workspace_id, tid=state.config.task_id, version=state.selection;
    await api.request(api.workspace(wid,'/refresh'),'POST',{},'task');
    if (version!==state.selection || wid!==state.workspace?.workspace_id) return;
    await task(tid,true);
    toast('已读取当前源码配置，下一次实验从当前任务值开始。');
}
async function showTrainingJob(job) {
    if (job.workspace_id !== state.workspace?.workspace_id) {
        if (!maySwitch()) return;
        await workspace(job.workspace_id, true);
    }
    if (!state.workspace || state.workspace.workspace_id !== job.workspace_id) return;
    state.view='overview';
    if (job.task_id && state.tasks.some(t=>t.task_id===job.task_id) && state.config?.task_id!==job.task_id) {
        if (!maySwitch()) return;
        await task(job.task_id,true);
    }
    state.selectedJob=job.job_id;
    if (!state.trainingJobs.some(j=>j.job_id===job.job_id)) state.trainingJobs.unshift(job);
    if (job.run_id) {
        await refreshRuns(true);
        if (state.allRuns.some(r=>r.run_id===job.run_id)) {
            await selectRun(job.run_id,true);
            await render();
            return;
        }
    }
    closeStream();api.cancel('run');++state.runSelection;
    Object.assign(state,{run:null,snapshot:null,metricsLoading:false,metricsError:null,queueRun:true});
    await render();
}
function subscribe(wid, rid, version, cursor) {
    closeStream();
    const stream = new EventSource('/api/v1' + api.workspace(wid, `/runs/${encodeURIComponent(rid)}/events?after=${encodeURIComponent(cursor)}`));
    state.stream = stream;
    let last = cursor;
    stream.onopen = () => {
        if (version === state.runSelection)
            connection(state.paused ? '显示已暂停' : state.workspace?.source === 'fixture' ? '样例实时演示' : '日志连接');
    };
    stream.onerror = () => {
        if (version === state.runSelection)
            connection('重连中', false);
    };
    stream.addEventListener('metrics_updated', event => {
        const data = JSON.parse(event.data);
        if (version !== state.runSelection || data.workspace_id !== state.workspace?.workspace_id || data.run_id !== state.run?.run_id || data.cursor === last)
            return;
        last = data.cursor;
        state.snapshot = data.data;
        updateSnapshot();
        if (!state.paused)
            connection(state.workspace?.source === 'fixture' ? '样例实时演示' : '日志连接');
    });
    stream.addEventListener('snapshot_required', async () => {
        stream.close();
        if (version !== state.runSelection)
            return;
        try {
            const snap = await api.request(api.workspace(wid, `/runs/${encodeURIComponent(rid)}/snapshot`), 'GET', undefined, 'run');
            if (version !== state.runSelection)
                return;
            state.snapshot = snap;
            updateSnapshot();
            subscribe(wid, rid, version, snap.cursor);
        }
        catch (e) {
            toast(e.message);
        }
    });
    stream.addEventListener('source_stale', event => {
        if (version !== state.runSelection)
            return;
        connection('数据源陈旧', false);
        toast(JSON.parse(event.data).data?.message || '数据源暂时不可用');
    });
}
function decorate() {
    hydrateIcons(document.querySelector('#view'));
    enhanceSelects(document.querySelector('#view'));
}
async function render() {
    const version = ++viewVersion;
    document.querySelectorAll('[data-nav]').forEach(x => x.classList.toggle('active',
        x.dataset.nav === state.view || (state.view === 'run-detail' && x.dataset.nav === 'history')));
    unbusy();
    if (state.view !== 'workbench') workbench.unmount();
    if (state.view === 'workbench' && state.workspace) {
        closeStream(); api.cancel('run');
        connection('3D 工作台');
        void workbench.mount(state.workspace, workbenchRun);
        workbenchRun = undefined;
    }
    else if (state.view === 'workspaces') renderWorkspaces();
    else if (state.view === 'run-detail' && state.workspace) renderRunDetail();
    else if (state.view === 'history' && state.workspace) {
        const wid = state.workspace.workspace_id;
        drafts = savedDrafts.get(wid) || [];
        renderHistory(drafts);
        decorate();
        document.querySelector('#history-status').textContent = '正在更新记录与草稿…';
        try {
            const [saved, scan] = await Promise.all([
                api.request(api.workspace(wid, '/drafts')),
                api.request(api.workspace(wid, '/runs/discovery')),
            ]);
            if (version !== viewVersion || state.workspace?.workspace_id !== wid || state.view !== 'history') return;
            drafts = saved;
            savedDrafts.set(wid, saved);
            state.discovery = scan;
            renderHistory(drafts);
        } catch (e) {
            if (version !== viewVersion || e.name === 'AbortError') return;
            document.querySelector('#history-status').textContent = e.message;
        }
    } else if (state.config || (state.view === 'overview' && state.workspace)) {
        if (state.view==='drafts') applyDraftBase(state.snapshot);
        renderOverview();
        updateRecordSelectors();
    } else if (state.workspace) {
        const title = state.configError ? '任务配置读取失败' : state.tasks.length ? '正在读取任务默认配置…' : '正在读取注册任务…';
        document.querySelector('#view').innerHTML = `<div class="empty-view" role="status"><span class="eyebrow">${esc(state.workspace.name)}</span><h2>${title}</h2><p>${esc(state.configError || '实验记录和工作区管理可以直接打开；配置加载完成后会显示在这里。')}</p>${state.tasks.length ? `<label for="task-select">选择注册任务</label><select id="task-select">${taskOptions(state.selectedTask)}</select>` : ''}${state.configError ? '<button class="button secondary" data-action="retry">重新读取</button>' : ''}</div>`;
    } else empty();
    decorate();
    training.rendered();
}
async function refreshRuns(force = false) {
    if (!state.workspace || refreshingRuns)
        return;
    refreshingRuns = true;
    const version = state.selection, wid = state.workspace.workspace_id;
    try {
        const inventory = await api.request(api.workspace(wid, '/runs?include_removed=true' + (force ? '&refresh=true' : '')));
        if (version !== state.selection)
            return;
        state.runInventory = inventory;
        state.allRuns = inventory.filter(r => !r.removed);
        state.runs = runsForTask(state.allRuns, state.config?.task_id);
        const availableRuns = state.queueRun || state.view === 'run-detail' ? state.allRuns : state.runs;
        const selectedRun = availableRuns.find(r => r.run_id === state.run?.run_id);
        if (selectedRun) state.run = selectedRun;
        updateRecordSelectors();
        if (state.run && !availableRuns.some(r => r.run_id === state.run.run_id)) {
            closeStream();
            state.run = null;
            state.snapshot = null;
            api.cancel('run'); ++state.runSelection;
            if (state.view === 'run-detail') await render();
            if (['overview', 'drafts'].includes(state.view)) {
                if (state.runs.length && state.config)
                    void selectRun(state.runs[0].run_id);
                else
                    await render();
            }
        }
        else if (!state.selectedJob && !state.run && state.runs.length && state.config && ['overview', 'drafts'].includes(state.view)) {
            void selectRun(state.runs[0].run_id);
        }
        else if (state.view === 'history')
            await render();
    }
    finally {
        refreshingRuns = false;
    }
}
const handleManagement = createManagement({
    maySwitch, render, runsChanged: refreshRuns,
    async workspacesChanged(wid, edited) {
        state.workspaces = await api.request('/workspaces');
        const current = state.workspaces.find(w => w.workspace_id === state.workspace?.workspace_id);
        renderWorkspaceSelect();
        if (!current) {
            closeStream();
            api.cancel();
            resetDraft();
            ++state.selection;
            ++state.runSelection;
            state.workspace = null;
            state.config = null;
            state.registeredConfig = null;
            state.tasks = [];
            state.runs = [];
            state.allRuns = [];
            state.runInventory = [];
            state.snapshot = null;
            if (state.workspaces.length && state.view !== 'workspaces')
                await workspace(state.workspaces[0].workspace_id, true);
            else
                await render();
        }
        else {
            state.workspace = current;
            if (edited || state.view === 'workspaces') {
                await refreshRuns(true);
                await render();
            }
            else if (wid && maySwitch())
                await workspace(wid, true);
        }
    },
});
function validDraft() {
    for (const input of document.querySelectorAll('input[data-path]'))
        if (!input.reportValidity())
            return false;
    if (Object.keys(state.invalidInputs).length) {
        toast('还有无效参数，请修正输入或逐项恢复默认后再保存／导出。');
        return false;
    }
    return true;
}
function payload() { return { task_id: state.config.task_id, base_config_revision: state.config.config_revision, overrides: trainingOverrides(), baseline: state.config.editorBase || null, notes: state.notes, ...(state.draft ? { draft_id: state.draft.draft_id, draft_revision: state.draft.draft_revision } : {}) }; }
async function save() {
    if (!state.config)
        return toast('请先选择工作区与任务');
    if (!validDraft())
        return;
    const sent = structuredClone(payload()), wid = state.workspace.workspace_id, version = state.selection;
    const saved = await api.request(api.workspace(wid, '/drafts'), 'POST', sent);
    if (version !== state.selection)
        return;
    state.draft = saved;
    refreshDirty();
    updateChangeIndicators();
    toast('下一次配置已保存；当前训练配置保持不变。');
}
async function tensorboard() {
    if (!state.workspace)
        return toast('请先选择工作区');
    if (state.run) {
        const tab = window.open('about:blank', '_blank');
        if (tab) tab.opener = null;
        try {
            const binding = await api.request(api.workspace(state.workspace.workspace_id,
                `/runs/${encodeURIComponent(state.run.run_id)}/tensorboard`));
            if (binding.url) {
                if (tab) tab.location.replace(binding.url);
                else toast('浏览器阻止了新窗口，请允许此页面打开弹窗。');
                return;
            }
            if (tab) tab.close();
            if (binding.managed)
                return toast(binding.state === 'starting' ? 'TensorBoard 正在启动，请稍后重试。'
                    : '本次训练的 TensorBoard 已停止，可按操作指南手动启动。');
        } catch (error) {
            if (tab) tab.close();
            return toast(error.message);
        }
    }
    if (state.workspace.tensorboard_url) {
        window.open(state.workspace.tensorboard_url, '_blank', 'noopener,noreferrer');
        toast('已打开 TensorBoard。运行标识：' + (state.snapshot?.run_path || '未选择训练记录'));
        return;
    }
    document.querySelector('#tb-dialog').showModal();
}
function rewardDetail(name) { const r = state.config.rewards.find(x => x.name === name); const inputs = Object.entries(r.params).map(([key, value]) => { const path = `env.rewards.${r.name}.params.${key}`; return typeof value === 'number' ? fieldInput({ path, label: key, type: 'number', default_value: value, editable: true }, state.overrides) : `<p class="mono muted" style="overflow-wrap:anywhere">${esc(key)}: ${esc(JSON.stringify(value))}</p>`; }).join(''); const current = state.snapshot?.task_id === state.config.task_id ? state.snapshot.reward_weights[r.name] : null; document.querySelector('#reward-detail').innerHTML = `<div class="dialog-header"><div><span class="eyebrow">REWARD TERM</span><h2>${esc(r.label)}</h2></div><button class="icon-button" data-action="close-dialog" aria-label="关闭">${icon('x')}</button></div><p class="mono muted" style="overflow-wrap:anywhere">${esc(r.func)}</p><p>初始权重 <span class="mono">${esc(compact(r.weight))}</span> · 日志中记录的权重 <span class="mono">${esc(compact(current))}</span></p>${r.scheduled ? '<p class="inline-alert">该项由课程管理；后续阶段可能覆盖初始权重。</p>' : ''}<div style="display:grid;gap:14px">${inputs || '<p class="muted">该项没有可编辑的标量参数。</p>'}</div><div class="dialog-actions"><button class="button primary" data-action="close-dialog">完成</button></div>`; document.querySelector('#reward-dialog').showModal(); }
document.addEventListener('input', event => {
    const el = event.target;
    if (el.matches('input[data-path]')) {
        const value = el.type === 'number' ? Number(el.value) : el.value;
        if (!el.checkValidity() || (el.type === 'number' && (!el.value || !Number.isFinite(value)))) {
            state.invalidInputs[el.dataset.path] = el.value;
            refreshDirty();
        }
        else
            change(el.dataset.path, value);
        updateChangeIndicators();
        diff();
    }
    if (el.id === 'notes') {
        state.notes = el.value;
        refreshDirty();
        updateChangeIndicators();
    }
});
document.addEventListener('change', event => {
    if (event.target.id === 'workspace-select')
        workspace(event.target.value);
    if (event.target.id === 'task-select') {
        state.selectedJob=null;state.queueRun=false;
        task(event.target.value);
    }
    if (event.target.id === 'run-select')
        selectRun(event.target.value);
});
document.addEventListener('click', async (event) => {
    const overviewTab = event.target.closest('[data-overview-tab]');
    if (overviewTab && state.view === 'overview') {
        setOverviewTab(overviewTab.dataset.overviewTab, true);
        return;
    }
    const nav = event.target.closest('[data-nav]');
    if (nav) {
        event.preventDefault();
        const fromWorkbench = state.view === 'workbench';
        if (nav.dataset.nav === 'workbench') { closeStream(); api.cancel('run'); ++state.runSelection; state.metricsLoading = false; }
        state.view = nav.dataset.nav;
        if (state.view==='drafts' && state.config && !state.config.editorBase && !dirty()) {
            const current=state.trainingJobs.find(j=>j.workspace_id===state.workspace.workspace_id && j.task_id===state.config.task_id && j.status==='running' && j.run_id);
            if (current && current.run_id!==state.run?.run_id) {
                await refreshRuns(true);
                if(state.allRuns.some(r=>r.run_id===current.run_id)) {state.selectedJob=current.job_id;await selectRun(current.run_id,true);return;}
            }
        }
        if (fromWorkbench && ['overview', 'drafts'].includes(state.view) && state.config && state.runs.length) {
            await selectRun(state.runs.find(r => r.run_id === state.run?.run_id)?.run_id || state.runs[0].run_id);
            return;
        }
        if (!state.selectedJob && ['overview', 'drafts'].includes(state.view) && state.config && (!state.run || state.run.task_id !== state.config.task_id)) {
            if (state.runs.length) { await selectRun(state.runs[0].run_id); return; }
            closeStream(); api.cancel('run'); ++state.runSelection;
            Object.assign(state, { run: null, snapshot: null, metricsLoading: false, metricsError: null });
            connection('该任务暂无记录', false);
        }
        await render();
        return;
    }
    const button = event.target.closest('[data-action]');
    if (!button)
        return;
    try {
        if (await handleManagement(button.dataset.action, button))
            return;
        switch (button.dataset.action) {
            case 'close-dialog':
                button.closest('dialog').close();
                break;
            case 'tensorboard':
                await tensorboard();
                break;
            case 'save-draft':
                await save();
                break;
            case 'toggle-advanced': {
                const advanced = document.querySelector('#advanced-fields');
                advanced.hidden = !advanced.hidden;
                button.setAttribute('aria-expanded', String(!advanced.hidden));
                break;
            }
            case 'reward-detail':
                rewardDetail(button.dataset.reward);
                break;
            case 'pause':
                state.paused = !state.paused;
                button.innerHTML = icon(state.paused ? 'play' : 'pause');
                button.setAttribute('aria-label', state.paused ? '恢复显示' : '暂停显示');
                connection(state.paused ? '显示已暂停' : state.workspace?.source === 'fixture' ? '样例实时演示' : '日志连接');
                if (!state.paused)
                    updateSnapshot();
                break;
            case 'export':
                if (!state.config)
                    toast('请先选择任务');
                else if (validDraft())
                    download('microduck-next-experiment.json', payload());
                break;
            case 'restore-field': {
                const path = button.dataset.restorePath;
                restoreField(path);
                document.querySelectorAll('input[data-path]').forEach(input => {
                    if (input.dataset.path === path)
                        input.value = String(defaultValue(path));
                });
                updateChangeIndicators();
                diff();
                break;
            }
            case 'reset-rewards':
                for (const path of new Set([...Object.keys(state.overrides), ...Object.keys(state.invalidInputs)]))
                    if (path.startsWith('env.rewards.'))
                        restoreField(path);
                await render();
                break;
            case 'inherit-run':
                if (!state.snapshot)
                    return toast('当前没有训练参数记录');
                for (const f of state.config.fields) {
                    const v = state.snapshot.effective_config[f.path];
                    if (v !== undefined)
                        change(f.path, v);
                }
                refreshDirty();
                await render();
                toast('已将本次已记录参数用于下一次草稿。');
                break;
            case 'retry':
                await workspace(state.workspace.workspace_id, true);
                break;
            case 'visualize-run': {
                workbench.unmount();
                workbenchRun = button.dataset.checkpoint ? {run_id:button.dataset.run,checkpoint_id:button.dataset.checkpoint} : button.dataset.run;
                state.view = 'workbench';
                await render();
                break;
            }
            case 'run-overview': {
                const run=state.allRuns.find(r=>r.run_id===button.dataset.run);
                if(!run || !maySwitch()) break;
                if(run.task_id && state.tasks.some(t=>t.task_id===run.task_id)) {
                    if(state.config?.task_id!==run.task_id || state.config?.editorBase) await task(run.task_id,true);
                } else {
                    api.cancel('task');++state.selection;
                    Object.assign(state,{config:null,registeredConfig:null,selectedTask:run.task_id||null,configLoading:false,configError:null,runs:[]});
                }
                Object.assign(state,{selectedJob:null,view:'overview',overviewTab:'summary'});
                await selectRun(run.run_id,true);
                break;
            }
            case 'open-run': {
                state.view = 'run-detail';
                await selectRun(button.dataset.run);
                break;
            }
            case 'load-draft': {
                const draft = drafts.find(d => d.draft_id === button.dataset.draft);
                if (!maySwitch())
                    return;
                if (draft.task_id !== state.config?.task_id)
                    await task(draft.task_id, true);
                if (state.config?.task_id !== draft.task_id) return;
                if (draft.baseline) applyDraftBase(null,draft.baseline);
                state.overrides = Object.fromEntries(Object.entries(draft.overrides).filter(([path,value])=>value!==defaultValue(path)));
                state.notes = draft.notes;
                state.draft = draft;
                state.invalidInputs = {};
                refreshDirty();
                state.view = 'drafts';
                await render();
                break;
            }
        }
    }
    catch (error) {
        toast(error.message);
    }
});
document.addEventListener('keydown', event => {
    if (!event.target.matches('.overview-tabs [role="tab"]')) return;
    const tabs=['summary','environment','evaluation'], current=tabs.indexOf(event.target.dataset.overviewTab);
    const next=event.key==='Home'?0:event.key==='End'?tabs.length-1:event.key==='ArrowRight'?(current+1)%tabs.length:event.key==='ArrowLeft'?(current+tabs.length-1)%tabs.length:null;
    if(next===null)return;
    event.preventDefault();setOverviewTab(tabs[next],true);
});
document.querySelector('#tb-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
        const w = await api.request(api.workspace(state.workspace.workspace_id), 'PATCH', Object.fromEntries(new FormData(event.target)));
        state.workspace = w;
        state.workspaces = state.workspaces.map(x => x.workspace_id === w.workspace_id ? w : x);
        event.target.closest('dialog').close();
        toast('TensorBoard 入口已保存。');
    }
    catch (e) {
        document.querySelector('#tb-form-error').textContent = e.message;
    }
});
window.addEventListener('beforeunload', event => {
    if (dirty()) {
        event.preventDefault();
        event.returnValue = '';
    }
});
hydrateIcons();
try {
    state.workspaces = await api.request('/workspaces');
    renderWorkspaceSelect();
    if (state.workspaces.length) {
        let remembered;
        try { remembered = localStorage.getItem('rl-studio-workspace'); } catch {}
        await workspace(state.workspaces.find(w => w.workspace_id === remembered)?.workspace_id || state.workspaces[0].workspace_id, true);
    }
    else
        empty();
}
catch (error) {
    displayError(error);
}
setInterval(() => {
    if (document.hidden || !state.workspace || document.querySelector('dialog[open]'))
        return;
    refreshRuns().catch(error => { if (error.name !== 'AbortError')
        connection('记录扫描暂不可用', false); });
}, 15000);
