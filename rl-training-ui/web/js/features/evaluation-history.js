import { api } from '../api.js';
import { state } from '../state.js';
import { evaluationData, evaluationPanel } from '../components/evaluation.js';
import { enhanceSelects } from '../components/select.js';

const records = new Map();
let timer = null;
const keyFor = snapshot => `${snapshot.workspace_id}/${snapshot.run_id}`;
function selectedSnapshot() {
    const snapshot = state.snapshot, run = state.run, workspace = state.workspace;
    if (!run || !workspace) return null;
    if (snapshot?.workspace_id === workspace.workspace_id && snapshot.run_id === run.run_id &&
        (!run.task_id || snapshot.task_id === run.task_id)) return snapshot;
    // Saved reports are independent of training-event loading, including errors.
    return {workspace_id:workspace.workspace_id, run_id:run.run_id, task_id:run.task_id,
        run_path:run.run_path, run_state:run.run_state, source:run.source, metrics:[], effective_config:{}};
}
function visible(snapshot) {
    const host = document.querySelector('#overview-panel-evaluation');
    return snapshot && state.view === 'overview' && host && !host.hidden &&
        state.workspace?.workspace_id === snapshot.workspace_id && state.run?.run_id === snapshot.run_id;
}
function entryFor(snapshot) {
    const key = keyFor(snapshot);
    if (!records.has(key)) records.set(key, {history:null, selected:'', loading:false, error:'', warnings:[], checkedAt:0});
    return records.get(key);
}
function render(snapshot, entry) {
    if (!visible(snapshot)) return;
    const host = document.querySelector('#overview-panel-evaluation');
    const report = entry.history?.find(item => String(item.iteration) === entry.selected) ||
        (entry.selected === '' ? entry.history?.[0] : null);
    const markup = evaluationPanel(snapshot, {...entry, report,
        emptyMessage:state.metricsError || (state.metricsLoading ? '正在读取评估结果…' : '暂无评估结果')});
    // Training updates must not close an open history menu or steal focus.
    if (host.evaluationMarkup === markup) return;
    host.evaluationMarkup = markup;
    host.innerHTML = markup;
    enhanceSelects(host);
    host.querySelector('#evaluation-history-select')?.addEventListener('change', event => {
        entry.selected = event.target.value === String(entry.history?.[0]?.iteration) ? '' : event.target.value;
        render(snapshot, entry);
        host.querySelector('.evaluation-history-controls .select-trigger')?.focus({preventScroll:true});
    });
    host.querySelector('#evaluation-history-refresh')?.addEventListener('click', () => void load(snapshot, entry));
}
async function load(snapshot, entry) {
    if (entry.loading || !visible(snapshot)) return;
    entry.loading = true; entry.error = ''; render(snapshot, entry);
    try {
        const result = await api.request(api.workspace(snapshot.workspace_id,
            `/runs/${encodeURIComponent(snapshot.run_id)}/evaluations`), 'GET', undefined, 'evaluation-history-' + keyFor(snapshot));
        if (result.workspace_id !== snapshot.workspace_id || result.run_id !== snapshot.run_id)
            throw Error('评估历史与所选训练记录不一致');
        entry.history = result.evaluations || []; entry.warnings = result.warnings || [];
        if (entry.selected && !entry.history.some(item => String(item.iteration) === entry.selected)) entry.selected = '';
    } catch (error) {
        if (error.name !== 'AbortError') entry.error = '评估历史读取失败：' + error.message;
    } finally {
        entry.loading = false; entry.checkedAt = Date.now();
        // Paint only into the same record, using its current status instead of the request's old snapshot.
        const current = selectedSnapshot();
        if (visible(current) && keyFor(current) === keyFor(snapshot)) render(current, entry);
    }
}
function schedule() {
    if (timer !== null) return;
    timer = setTimeout(() => {
        timer = null;
        const snapshot = selectedSnapshot();
        if (!visible(snapshot)) return;
        const entry = entryFor(snapshot), status = evaluationData(snapshot);
        if (snapshot.run_state === 'running' || status.active?.value > 0 || status.queued?.value > 0)
            void load(snapshot, entry);
        schedule();
    }, 15000);
}
export function updateEvaluation(snapshot) {
    snapshot = snapshot || selectedSnapshot();
    if (!snapshot) {
        const host = document.querySelector('#overview-panel-evaluation');
        if (host && !host.hidden) {
            host.evaluationMarkup = null;
            host.innerHTML = evaluationPanel(null);
        }
        return;
    }
    if (!visible(snapshot)) return;
    const entry = entryFor(snapshot), status = evaluationData(snapshot);
    const signature = `${status.step}/${status.failed?.step}/${status.failed?.value}`;
    render(snapshot, entry);
    if (!entry.checkedAt || signature !== entry.signature || Date.now() - entry.checkedAt > 15000) {
        entry.signature = signature;
        void load(snapshot, entry);
    }
    schedule();
}
