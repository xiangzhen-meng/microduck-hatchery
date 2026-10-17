import { esc } from './dom.js';
export function chart(history = []) {
    const w = 700, h = 218, p = { l: 40, r: 12, t: 15, b: 28 };
    const values = history.filter(x => Number.isFinite(x.value));
    if (!values.length)
        return `<svg class="chart" viewBox="0 0 ${w} ${h}"><text x="350" y="112" text-anchor="middle">暂无奖励趋势，等待数据写入</text></svg>`;
    const min = Math.min(0, ...values.map(x => x.value));
    let max = Math.max(...values.map(x => x.value)) * 1.1;
    if (max <= min)
        max = min + 1;
    const first = history[0].step, last = history.at(-1).step;
    const x = s => p.l + (s - first) / (last - first || 1) * (w - p.l - p.r);
    const y = v => p.t + (max - v) / (max - min) * (h - p.t - p.b);
    let paths = [], segment = [];
    for (const e of history) {
        if (!Number.isFinite(e.value)) {
            if (segment.length)
                paths.push(segment);
            segment = [];
        }
        else
            segment.push([x(e.step), y(e.value), e]);
    }
    if (segment.length)
        paths.push(segment);
    let grid = '';
    for (let i = 0; i <= 3; i++) {
        const val = min + (max - min) * i / 3;
        const yy = y(val);
        grid += `<line x1="${p.l}" x2="${w - p.r}" y1="${yy}" y2="${yy}" stroke="#e5e8dd" stroke-dasharray="3 4"/><text x="${p.l - 9}" y="${yy + 3}" text-anchor="end">${val.toFixed(0)}</text>`;
    }
    for (let i = 0; i <= 4; i++) {
        const step = first + (last - first) * i / 4;
        grid += `<text x="${x(step)}" y="${h - 6}" text-anchor="${i === 0 ? 'start' : i === 4 ? 'end' : 'middle'}">${Math.round(step).toLocaleString('en-US')}</text>`;
    }
    let lines = paths.map(points => { const d = points.map(([xx, yy], i) => (i ? 'L' : 'M') + xx.toFixed(2) + ' ' + yy.toFixed(2)).join(' '); const area = d + ` L${points.at(-1)[0]} ${h - p.b} L${points[0][0]} ${h - p.b}Z`; return `<path d="${area}" fill="url(#reward-area)"/><path d="${d}" fill="none" stroke="#466448" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>`; }).join('');
    const dots = values.map(v => `<circle cx="${x(v.step)}" cy="${y(v.value)}" r="4" fill="transparent"><title>Iteration ${Math.round(v.step)} · ${esc(v.value.toFixed(3))}</title></circle>`).join('');
    return `<svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="最近训练总奖励趋势"><defs><linearGradient id="reward-area" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#b6c6a8" stop-opacity=".42"/><stop offset="100%" stop-color="#b6c6a8" stop-opacity=".03"/></linearGradient></defs>${grid}${lines}${dots}<circle cx="${x(values.at(-1).step)}" cy="${y(values.at(-1).value)}" r="3.5" fill="#466448" stroke="#fffefa" stroke-width="2"/></svg>`;
}
