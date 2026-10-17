export const state = {
    workspaces: [], workspace: null, tasks: [], config: null, registeredConfig: null, runs: [], allRuns: [],
    runInventory: [], discovery: null, showRemoved: false, run: null, snapshot: null,
    overrides: {}, invalidInputs: {}, notes: '', draft: null, paused: false,
    configLoading: false, configError: null, metricsLoading: false, metricsError: null,
    trainingJobs: [], trainingDevices: null, trainingGpu: null, selectedJob: null, queueRun: false, trainingStarting: false,
    selectedTask: null, runSelection: 0, selection: 0, stream: null, view: 'overview', overviewTab: 'summary', unsaved: false,
};
export function closeStream() {
    state.stream?.close();
    state.stream = null;
}
export function dirty() { return state.unsaved; }
export function resetDraft() {
    state.overrides = {};
    state.invalidInputs = {};
    state.notes = '';
    state.draft = null;
    refreshDirty();
}
export function defaultValue(path) {
    const field = state.config?.fields.find(f => f.path === path);
    if (field)
        return field.default_value;
    const parts = path.split('.');
    const reward = state.config?.rewards.find(r => r.name === parts[2]);
    return parts[3] === 'weight' ? reward?.weight : reward?.params[parts[4]];
}
export function fieldStatus(path) {
    const current = path in state.overrides ? state.overrides[path] : defaultValue(path);
    const saved = path in (state.draft?.overrides || {}) ? state.draft.overrides[path] : defaultValue(path);
    return { changed: current !== defaultValue(path), pending: current !== saved,
        invalid: path in state.invalidInputs, original: defaultValue(path), current };
}
export function refreshDirty() {
    const baseline = state.draft?.overrides || {};
    const paths = new Set([...Object.keys(state.overrides), ...Object.keys(baseline)]);
    state.unsaved = Object.keys(state.invalidInputs).length > 0 ||
        [...paths].some(path => fieldStatus(path).pending) || state.notes !== (state.draft?.notes || '');
}
export function change(path, value) {
    delete state.invalidInputs[path];
    if (value === defaultValue(path))
        delete state.overrides[path];
    else
        state.overrides[path] = value;
    refreshDirty();
}
export function restoreField(path) {
    delete state.invalidInputs[path];
    delete state.overrides[path];
    refreshDirty();
}
