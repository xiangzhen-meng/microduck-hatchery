import { api } from '../api.js';
import { state, resetDraft } from '../state.js';
import { toast } from '../components/dom.js';
import { taskOptions } from '../components/task-options.js';
import { enhanceSelects } from '../components/select.js';
export function createManagement({ workspacesChanged, runsChanged, render, maySwitch }) {
    function workspaceDialog(wid) {
        const form = document.querySelector('#workspace-form');
        const w = state.workspaces.find(x => x.workspace_id === wid);
        form.reset();
        form.dataset.workspace = wid || '';
        form.querySelector('h2').textContent = w ? '编辑工作区' : '添加你的工作区';
        for (const key of ['name', 'repo_path', 'tensorboard_url'])
            form.elements[key].value = w?.[key] || '';
        form.elements.repo_path.readOnly = !!w;
        form.elements.repo_path.required = !w;
        form.elements.logs_roots.value = (w?.logs_roots || []).join('\n');
        form.elements.auto_logs.checked = w?.auto_logs ?? true;
        document.querySelector('#workspace-form-error').textContent = '';
        document.querySelector('#workspace-dialog').showModal();
    }
    function importDialog(run) {
        const form = document.querySelector('#run-form');
        form.reset();
        form.elements.run_path.value = run?.run_path || '';
        form.elements.title.value = run?.title || '';
        form.elements.task_id.innerHTML = taskOptions(run?.task_id, true);
        form.elements.task_id.value = run?.task_id || '';
        document.querySelector('#run-form-error').textContent = '';
        enhanceSelects(form);
        document.querySelector('#run-dialog').showModal();
    }
    document.querySelector('#workspace-form').addEventListener('submit', async (event) => {
        event.preventDefault();
        const form = event.target, button = form.querySelector('[type="submit"]');
        const wid = form.dataset.workspace;
        button.disabled = true;
        try {
            const data = Object.fromEntries(new FormData(form));
            data.logs_roots = data.logs_roots.split('\n').map(x => x.trim()).filter(Boolean);
            data.auto_logs = form.elements.auto_logs.checked;
            if (wid)
                delete data.repo_path;
            const w = await api.request(wid ? api.workspace(wid) : '/workspaces', wid ? 'PATCH' : 'POST', data);
            form.closest('dialog').close();
            await workspacesChanged(w.workspace_id, !!wid);
            toast(wid ? '工作区目录已更新。' : '工作区已添加，开始只读识别日志。');
        }
        catch (e) {
            document.querySelector('#workspace-form-error').textContent = e.message;
        }
        finally {
            button.disabled = false;
        }
    });
    document.querySelector('#run-form').addEventListener('submit', async (event) => {
        event.preventDefault();
        const form = event.target, button = form.querySelector('[type="submit"]');
        const wid = state.workspace.workspace_id;
        button.disabled = true;
        try {
            await api.request(api.workspace(wid, '/runs'), 'POST', Object.fromEntries(new FormData(form)));
            form.closest('dialog').close();
            if (state.workspace?.workspace_id === wid)
                await runsChanged(true);
            toast('记录已登记；原始日志保持不变。');
        }
        catch (e) {
            document.querySelector('#run-form-error').textContent = e.message;
        }
        finally {
            button.disabled = false;
        }
    });
    return async function handle(action, button) {
        switch (action) {
            case 'add-workspace':
                workspaceDialog();
                return true;
            case 'edit-workspace':
                workspaceDialog(button.dataset.workspace);
                return true;
            case 'remove-workspace': {
                const wid = button.dataset.workspace;
                const w = state.workspaces.find(x => x.workspace_id === wid);
                if (wid === state.workspace?.workspace_id && !maySwitch())
                    return true;
                if (!confirm(`移除“${w.name}”的 Web 登记？源码、日志、模型和训练进程全部保留。`))
                    return true;
                await api.request(api.workspace(wid), 'DELETE', {});
                await workspacesChanged(null, true);
                toast('工作区登记已移除，磁盘文件保留。');
                return true;
            }
            case 'import-run':
                if (state.workspace?.source === 'fixture')
                    return toast('请先在工作区管理中添加个人工作区，再登记真实日志。'), true;
                if (!state.workspace)
                    return toast('请先添加工作区'), true;
                importDialog();
                return true;
            case 'classify-run':
                importDialog(state.allRuns.find(x => x.run_id === button.dataset.run));
                return true;
            case 'remove-run': {
                const run = state.allRuns.find(x => x.run_id === button.dataset.run);
                if (!confirm(`移除“${run.title}”的 Web 登记？原始日志与模型保留，可在已移除记录中恢复。`))
                    return true;
                await api.request(api.workspace(state.workspace.workspace_id, `/runs/${encodeURIComponent(run.run_id)}`), 'DELETE', {});
                await runsChanged(true);
                toast('记录已移除；自动扫描不会重新加入。');
                return true;
            }
            case 'restore-run':
                await api.request(api.workspace(state.workspace.workspace_id, `/runs/${encodeURIComponent(button.dataset.run)}/restore`), 'POST', {});
                await runsChanged(true);
                toast('记录登记已恢复。');
                return true;
            case 'remove-draft':
                if (!confirm('删除这份 Web 配置草稿？原始训练记录和模型保留。'))
                    return true;
                await api.request(api.workspace(state.workspace.workspace_id, `/drafts/${encodeURIComponent(button.dataset.draft)}`), 'DELETE', {});
                if (state.draft?.draft_id === button.dataset.draft)
                    resetDraft();
                await render();
                toast('配置草稿已删除。');
                return true;
            case 'refresh-runs':
                await runsChanged(true);
                toast('记录列表已重新扫描。');
                return true;
            case 'toggle-removed':
                state.showRemoved = !state.showRemoved;
                await render();
                return true;
            default: return false;
        }
    };
}
