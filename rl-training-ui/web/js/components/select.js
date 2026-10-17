import { esc } from './dom.js';
import { icon } from './icons.js';

const instances = new Set();
const bySelect = new WeakMap();
let opened = null;
let serial = 0;

function presentation(option) {
    const text = option?.textContent || '';
    const match = text.match(/^(.*) · (\d+ 次记录)$/);
    return { label: match ? match[1] : text, count: match?.[2] || '', description: option?.dataset.description || '' };
}
function labelMarkup(option) {
    const item = presentation(option);
    return `<span class="select-label">${esc(item.label)}</span>${item.count ? `<span class="select-count">${esc(item.count)}</span>` : ''}`;
}
function options(instance) { return [...instance.native.options]; }
function position(instance) {
    const rect = instance.trigger.getBoundingClientRect();
    const padding = 12, gap = 7;
    const desired = instance.kind === 'task' ? 380 : instance.kind === 'workspace' ? 340 : 320;
    const width = Math.min(Math.max(rect.width, desired), innerWidth - padding * 2);
    const below = innerHeight - rect.bottom - padding - gap;
    const above = rect.top - padding - gap;
    const upward = below < 180 && above > below;
    const available = Math.max(80, upward ? above : below);
    const height = Math.min(340, available);
    instance.menu.style.width = width + 'px';
    instance.menu.style.maxHeight = height + 'px';
    instance.menu.style.left = Math.max(padding, Math.min(rect.left, innerWidth - width - padding)) + 'px';
    instance.menu.style.top = (upward ? Math.max(padding, rect.top - instance.menu.offsetHeight - gap) : rect.bottom + gap) + 'px';
}
function activate(instance, index, scroll = false) {
    const items = options(instance);
    instance.active = index;
    instance.menu.querySelectorAll('[role="option"]').forEach((item, i) => item.classList.toggle('is-active', i === index));
    if (index >= 0 && items[index]) {
        instance.trigger.setAttribute('aria-activedescendant', instance.menu.id + '-option-' + index);
        if (scroll) instance.menu.children[index]?.scrollIntoView({ block: 'nearest' });
    } else instance.trigger.removeAttribute('aria-activedescendant');
}
function renderOptions(instance) {
    instance.menu.innerHTML = options(instance).map((option, index) => {
        const item = presentation(option), selected = option.index === instance.native.selectedIndex;
        return `<button type="button" role="option" tabindex="-1" id="${instance.menu.id}-option-${index}" data-option="${index}" aria-selected="${selected}" ${option.disabled ? 'disabled aria-disabled="true"' : ''} class="select-option ${selected ? 'is-selected' : ''}"><span class="select-option-copy"><span class="select-option-title">${esc(item.label)}</span>${item.description ? `<span class="select-description">${esc(item.description)}</span>` : ''}</span>${item.count ? `<span class="select-count">${esc(item.count)}</span>` : ''}<span class="select-check">${selected ? icon('check') : ''}</span></button>`;
    }).join('');
}
function sync(instance) {
    if (!instance.native.isConnected) return;
    instance.trigger.innerHTML = labelMarkup(instance.native.selectedOptions[0]) + `<span class="select-chevron">${icon('chevron')}</span>`;
    instance.trigger.disabled = instance.native.disabled || !instance.native.options.length;
    instance.trigger.title = instance.native.title || instance.native.selectedOptions[0]?.textContent || '';
    instance.trigger.setAttribute('aria-label', instance.name + '：' + (instance.native.selectedOptions[0]?.textContent || '没有可选项'));
    if (opened === instance) {
        if (instance.trigger.disabled) return close();
        renderOptions(instance);
        activate(instance, instance.native.selectedIndex);
        position(instance);
    }
}
function close(focus = false) {
    if (!opened) return;
    const instance = opened;
    opened = null;
    if (typeof instance.menu.hidePopover === 'function' && instance.menu.matches(':popover-open')) instance.menu.hidePopover();
    instance.menu.hidden = true;
    instance.trigger.setAttribute('aria-expanded', 'false');
    instance.trigger.removeAttribute('aria-activedescendant');
    if (focus && instance.trigger.isConnected) instance.trigger.focus({ preventScroll: true });
}
function open(instance) {
    if (instance.trigger.disabled) return;
    close();
    opened = instance;
    instance.search = '';
    renderOptions(instance);
    instance.menu.hidden = false;
    if (typeof instance.menu.showPopover === 'function') instance.menu.showPopover();
    instance.trigger.setAttribute('aria-expanded', 'true');
    position(instance);
    activate(instance, instance.native.selectedIndex, true);
}
function choose(instance, index) {
    const option = options(instance)[index];
    if (!option || option.disabled) return;
    const old = instance.native.value;
    instance.native.value = option.value;
    close(true);
    sync(instance);
    if (instance.native.value !== old) instance.native.dispatchEvent(new Event('change', { bubbles: true }));
    queueMicrotask(() => sync(instance));
}
function move(instance, delta, edge) {
    const allowed = options(instance).map((option, index) => option.disabled ? -1 : index).filter(index => index >= 0);
    if (!allowed.length) return;
    const at = allowed.indexOf(instance.active);
    const next = edge === 'first' ? 0 : edge === 'last' ? allowed.length - 1 : Math.max(0, Math.min(allowed.length - 1, at + delta));
    activate(instance, allowed[next], true);
}
function keydown(instance, event) {
    if (event.key === 'Escape') {
        if (opened === instance) { event.preventDefault(); event.stopPropagation(); close(true); }
        return;
    }
    if (event.key === 'Tab') { close(); return; }
    if (['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) {
        event.preventDefault();
        if (opened !== instance) open(instance);
        move(instance, event.key === 'ArrowUp' ? -1 : 1, event.key === 'Home' ? 'first' : event.key === 'End' ? 'last' : null);
    } else if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        if (opened === instance) choose(instance, instance.active);
        else open(instance);
    } else if (event.key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey && !event.isComposing) {
        event.preventDefault();
        if (opened !== instance) open(instance);
        instance.search = Date.now() - (instance.searchedAt || 0) > 700 ? event.key : instance.search + event.key;
        instance.searchedAt = Date.now();
        const index = options(instance).findIndex(option => !option.disabled && option.textContent.toLocaleLowerCase().startsWith(instance.search.toLocaleLowerCase()));
        if (index >= 0) activate(instance, index, true);
    }
}
function cleanup() {
    for (const instance of instances) {
        if (instance.native.isConnected) continue;
        if (opened === instance) close();
        instance.observer.disconnect();
        instance.abort.abort();
        instance.menu.remove();
        instances.delete(instance);
        bySelect.delete(instance.native);
    }
}
export function enhanceSelects(root = document) {
    cleanup();
    root.querySelectorAll('select').forEach(native => {
        const existing = bySelect.get(native);
        if (existing) return sync(existing);
        const id = 'studio-select-' + ++serial;
        const labels = [...(native.labels || [])];
        const name = native.getAttribute('aria-label') || labels.map(label => [...label.childNodes].filter(node => node.nodeType === 3).map(node => node.textContent).join('').trim()).join(' ') || '选择';
        const kind = native.id === 'workspace-select' ? 'workspace' : native.id === 'task-select' ? 'task' : native.id === 'run-select' ? 'run' : 'field';
        const wrap = document.createElement('div');
        wrap.className = 'studio-select select-' + kind;
        const trigger = document.createElement('button');
        trigger.type = 'button';
        trigger.id = id + '-trigger';
        trigger.className = 'select-trigger';
        trigger.setAttribute('role', 'combobox');
        trigger.setAttribute('aria-haspopup', 'listbox');
        trigger.setAttribute('aria-expanded', 'false');
        trigger.setAttribute('aria-controls', id + '-menu');
        const menu = document.createElement('div');
        menu.id = id + '-menu';
        menu.className = 'select-menu';
        menu.setAttribute('role', 'listbox');
        menu.setAttribute('aria-label', name);
        menu.setAttribute('popover', 'manual');
        menu.hidden = true;
        native.before(wrap);
        wrap.append(trigger, native);
        (native.closest('dialog') || document.body).append(menu);
        native.classList.add('select-native');
        native.tabIndex = -1;
        native.setAttribute('aria-hidden', 'true');
        labels.forEach(label => label.htmlFor = trigger.id);
        const abort = new AbortController();
        const instance = { native, trigger, menu, wrap, kind, name, active: native.selectedIndex, abort };
        const listener = { signal: abort.signal };
        trigger.addEventListener('click', () => opened === instance ? close() : open(instance), listener);
        trigger.addEventListener('keydown', event => keydown(instance, event), listener);
        native.addEventListener('change', () => queueMicrotask(() => sync(instance)), listener);
        menu.addEventListener('click', event => {
            const option = event.target.closest('[data-option]');
            if (option) choose(instance, Number(option.dataset.option));
        }, listener);
        menu.addEventListener('pointermove', event => {
            const option = event.target.closest('[data-option]');
            if (option && !option.disabled && instance.active !== Number(option.dataset.option)) activate(instance, Number(option.dataset.option));
        }, listener);
        instance.observer = new MutationObserver(() => sync(instance));
        instance.observer.observe(native, { attributes: true, childList: true, subtree: true, characterData: true });
        instances.add(instance);
        bySelect.set(native, instance);
        sync(instance);
    });
}

document.addEventListener('pointerdown', event => {
    if (opened && !opened.trigger.contains(event.target) && !opened.menu.contains(event.target)) close();
});
document.addEventListener('close', event => {
    if (opened?.native.closest('dialog') === event.target) close();
}, true);
window.addEventListener('resize', () => { if (opened) position(opened); });
document.addEventListener('scroll', event => {
    if (opened && event.target !== opened.menu && !opened.menu.contains(event.target)) close();
}, true);
new MutationObserver(records => {
    if (records.some(record => [...record.removedNodes].some(node => node.nodeType === 1 && (node.matches('select, .studio-select') || node.querySelector('select'))))) cleanup();
}).observe(document.body, { childList: true, subtree: true });
