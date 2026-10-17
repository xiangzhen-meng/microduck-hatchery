import { state, fieldStatus } from '../state.js';
import { esc, compact } from './dom.js';
import { icon } from './icons.js';
function appearance(path) {
    const status = fieldStatus(path);
    const label = status.invalid ? '输入无效' : status.changed ?
        (status.pending ? '已改 · 待保存' : '已改 · 已保存') :
        (status.pending ? '默认 · 待保存' : '默认');
    const title = status.invalid ? '请修正输入或恢复默认后再保存／导出' :
        `当前配置：${compact(status.original)}；下次配置：${compact(status.current)}。${status.pending ? '尚未保存到草稿。' : status.changed ? '已保存到草稿。' : '与当前配置一致。'}`;
    return { ...status, label, title, tone: status.invalid ? 'invalid' : status.pending ? 'pending' : status.changed ? 'saved' : 'default' };
}
export function changeIndicator(path) {
    const a = appearance(path);
    return `<div class="change-indicator" data-change-path="${esc(path)}"><span class="change-badge ${a.tone}" title="${esc(a.title)}" role="status">${esc(a.label)}</span><button type="button" class="restore-field" data-action="restore-field" data-restore-path="${esc(path)}" aria-label="恢复 ${esc(path)} 的当前配置值" title="逐项恢复当前配置" ${a.changed || a.invalid ? '' : 'hidden'}>${icon('reset')}</button></div>`;
}
export function updateChangeIndicators() {
    document.querySelectorAll('[data-change-path]').forEach(el => {
        const a = appearance(el.dataset.changePath);
        const badge = el.querySelector('.change-badge');
        badge.textContent = a.label;
        badge.title = a.title;
        badge.className = 'change-badge ' + a.tone;
        el.querySelector('button').hidden = !a.changed && !a.invalid;
    });
    document.querySelectorAll('input[data-path]').forEach(el => {
        const a = appearance(el.dataset.path);
        el.classList.toggle('modified', a.changed);
        el.setAttribute('aria-invalid', String(a.invalid));
    });
    const indicator = document.querySelector('#saved-indicator');
    if (indicator)
        indicator.textContent = state.unsaved ? '有未保存修改 · 请核对差异后保存' :
            state.draft ? '已保存 · ' + new Date(state.draft.saved_at).toLocaleTimeString('zh-CN') :
                '与当前配置一致 · 草稿保存在训练台';
}
