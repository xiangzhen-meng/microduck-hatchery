export class StudioApi {
    constructor() { this.controllers = new Map(); }
    signal(scope) {
        if (!this.controllers.has(scope)) this.controllers.set(scope, new AbortController());
        return this.controllers.get(scope).signal;
    }
    cancel(scope) {
        for (const [key, controller] of this.controllers) {
            if (scope === undefined || key === scope) {
                controller.abort();
                this.controllers.delete(key);
            }
        }
    }
    async request(path, method = 'GET', body, scope = 'workspace') {
        const r = await fetch('/api/v1' + path, { method, signal: this.signal(scope), headers: body ? { 'Content-Type': 'application/json' } : {}, body: body ? JSON.stringify(body) : undefined });
        const json = await r.json();
        if (!r.ok)
            throw new Error(json.error?.message || '接口请求失败');
        if (json.schema_version !== 1)
            throw new Error('接口版本不兼容');
        return json.data;
    }
    workspace(wid, path = '') { return `/workspaces/${encodeURIComponent(wid)}${path}`; }
}
export const api = new StudioApi();
