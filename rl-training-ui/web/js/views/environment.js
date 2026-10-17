import { state } from '../state.js';
import { esc, number, withUnit } from '../components/dom.js';
import { measured, metricSource } from '../components/provenance.js';
import { environmentContext, courseState, coreMetrics, COMMAND_LABELS, commandClassification, commandLabel } from '../components/environment-data.js';
import { survivalSummary } from '../components/survival.js';
import { updateEvaluation } from '../features/evaluation-history.js';

const LABELS = {
    weight: '奖励权重', range: '扰动幅度', rel_standing_envs: '站立比例', std: '跟随容差 std',
    lin_vel_range: '线速度上限', ang_vel_range: '转向速度上限', velocity_range: '速度扰动范围',
    ranges: '命令范围', params: '参数', prone_prob: '趴卧比例', crouch_prob: '蹲伏比例',
    face_down_prob: '面朝下比例', limit_angle: '姿态角阈值', x: 'x', y: 'y', z: 'z',
    roll: 'roll', pitch: 'pitch', yaw: 'yaw', proportion: '地形占比',
    height_range: '高度范围', noise_range: '高度噪声范围', slope_range: '坡度范围',
    step_height_range: '台阶高度范围', obstacle_height_range: '障碍高度范围',
    frequency_range: '频率范围', amplitude_range: '幅值范围', step_width: '台阶宽度',
    probabilities: '初始姿态占比', thresholds: '各姿态成功率阈值', back_min_deg: '仰卧起点最小侧倾角',
    head_ranges: '头部目标范围', body_ranges: '身体目标范围', zero_command_prob: '零姿态命令概率',
    push_velocity: '推扰速度幅度', domain_randomization: '域随机化',
    trunk_com_range: '躯干重心扰动', head_com_range: '头部重心扰动',
    friction_scale_range: '摩擦缩放范围', armature_scale_range: '转子惯量缩放范围',
    progression: '阶段推进方式', duration_iterations: '阶段持续轮数', required_windows: '连续合格窗口数',
};
function format(value) {
    if (value === null || value === undefined) return '未保存';
    if (typeof value === 'number') return measured(value, 4);
    if (typeof value === 'boolean') return value ? '开启' : '关闭';
    if (Array.isArray(value)) return '[' + value.map(format).join(', ') + ']';
    if (typeof value === 'object') return Object.entries(value).map(([k,v]) => (LABELS[k] || k) + ': ' + format(v)).join(' · ');
    return String(value);
}
function liveValue(metric, unit='') {
    if (!metric || metric.quality !== 'valid' || !Number.isFinite(metric.value)) return '未采集';
    return unit === 'ratio' ? measured(metric.value * 100, 2) : measured(metric.value, unit==='%'?2:unit==='个'?0:4);
}
function fields(items) {
    if (!items?.length) return '<p class="environment-empty">未保存相关配置。</p>';
    return `<dl class="environment-facts">${items.map(f => `<div><dt>${esc(withUnit(LABELS[f.label] || f.label,f.unit))}</dt><dd title="${esc(f.path + '\n' + (f.source || '来源未保存'))}">${esc(format(f.value))}</dd></div>`).join('')}</dl>`;
}
function courseCompact(environment, snapshot) {
    const courses = environment?.curricula || [];
    if (!courses.length) return '';
    return `<div class="course-strip"><span class="course-strip-label">课程阶段</span><ul>${courses.map(c => `<li><span>${esc(c.label)}</span><strong>${esc(courseState(c, snapshot).label)}</strong></li>`).join('')}</ul><button class="link-button" data-overview-tab="environment">查看课程详情 →</button></div>`;
}
function currentMetrics(environment, snapshot) {
    const courseTags=new Set((environment.curricula||[]).map(c=>c.metric_tag));
    const rows=coreMetrics(snapshot,environment).filter(r=>r.tag && !courseTags.has(r.tag));
    const values=new Map((snapshot?.metrics||[]).map(m=>[m.tag,m]));
    const valid=m=>m?.quality==='valid' && Number.isFinite(m.value);
    const metric=(tag,step=null)=>{
        const item=values.get(tag);
        return valid(item) && (step===null || item.step===step)?item:null;
    };
    const cell=(tag,unit='',step=null)=>{
        const item=metric(tag,step),previous=values.get(tag);
        const stale=valid(previous) && step!==null && previous.step!==step;
        return `<td class="mono ${item?'':'muted'}" title="${esc(metricSource(snapshot,tag)+(stale?'\n与该行轮次不同，不拼接历史值。':''))}">${esc(item?liveValue(item,unit):stale?'本轮未采集':'未采集')}</td>`;
    };
    const relativeCell=row=>{
        if(row.relativeApplicable===false)return `<td class="muted" title="${esc(row.relativeReason)}">不适用</td>`;
        if(!row.relativeTag)return '<td class="muted">未采集</td>';
        const label=row.relativeSamples===0 ? '无有效样本' : liveValue(row.relativeMetric,'ratio');
        const description=['逐个有效样本计算 |实际 − 目标| / |目标|，再取均值（MAPE）。',metricSource(snapshot,row.relativeTag),
            row.relativeMinimum!=null ? `${withUnit('目标幅度',row.unit)}至少 ${row.relativeMinimum}。` : '目标阈值未采集。',
            row.relativeSamples!=null ? `本轮相对误差有效样本 ${row.relativeSamples}；绝对误差可包含额外的近零目标样本。` : '有效样本数未采集。',
            !row.relativeMetric && row.relativeSamples!==0 ? '没有与绝对误差同一轮的相对误差日志，无法补算。' : ''].filter(Boolean).join('\n');
        return `<td class="mono ${row.relativeMetric ? '' : 'muted'}" title="${esc(description)}">${esc(label)}</td>`;
    };
    const table=(items,relative=false)=>`<div class="environment-table-wrap"><table class="environment-table live-environment-table ${relative?'with-relative':''}"><thead><tr><th>指标</th><th>最近值</th>${relative?'<th>相对误差（%）</th>':''}<th>日志轮次</th></tr></thead><tbody>${items.map(r=>`<tr><td>${esc(withUnit(r.label,r.unit==='ratio'?'%':r.unit))}</td>${cell(r.tag,r.unit)}${relative?relativeCell(r):''}<td class="mono muted">${esc(number(r.metric?.step,0))}</td></tr>`).join('')}</tbody></table></div>`;
    const panel=(title,items,note='',key=null)=>!items.length?'':`<section class="section-panel environment-panel">${key?`<details data-environment-section="${esc(key)}"><summary class="environment-section-summary">${esc(title)} <small>${items.length} 项</small></summary>`:`<div class="environment-heading"><h2>${esc(title)}</h2></div>`}${note?`<p class="environment-note">${esc(note)}</p>`:''}${table(items,items.some(r=>r.relativeTag))}${key?'</details>':''}</section>`;
    const globalTracking=axis=>rows.filter(r=>r.tag.endsWith('/tracking_mae_'+axis) && !r.category).sort((a,b)=>(b.metric?.step??-1)-(a.metric?.step??-1))[0];
    const survival=survivalSummary(snapshot),summary=[];
    if(values.has('Train/mean_episode_length'))summary.push({label:survival.label,value:metric('Train/mean_episode_length')?survival.value:'未采集',title:survival.tooltip});
    if(values.has('Train/mean_reward'))summary.push({label:'平均回合奖励',value:liveValue(metric('Train/mean_reward')),title:metricSource(snapshot,'Train/mean_reward')});
    for(const [axis,label] of [['xy','全局瞬时平面 MAE'],['yaw','全局瞬时转向 MAE']]){
        const row=globalTracking(axis);
        if(row)summary.push({label:withUnit(label,row.unit),value:liveValue(row.metric,row.unit),title:metricSource(snapshot,row.tag)});
    }
    let html=`<section class="section-panel environment-panel"><div class="environment-heading"><h2>核心实时值</h2><span class="muted small">${snapshot?.last_metric_at?'最近日志 · '+esc(new Date(snapshot.last_metric_at).toLocaleString('zh-CN',{hour12:false,timeZone:'Asia/Shanghai'})):'暂无指标日志'}</span></div><dl class="environment-core-values">${summary.map(r=>`<div><dt>${esc(r.label)}</dt><dd class="mono" title="${esc(r.title)}">${esc(r.value)}</dd></div>`).join('')}</dl>${summary.length?'':'<p class="environment-empty">暂无已采集的核心指标。</p>'}</section>`;

    const categories=Object.keys(COMMAND_LABELS).filter(name=>values.has('Metrics/command_envs/'+name)||[...values.keys()].some(tag=>tag.startsWith('Metrics/command_tracking/'+name+'/')));
    if(categories.length){
        const latest=Math.max(-1,...categories.map(name=>values.get('Metrics/command_envs/'+name)?.step??-1),...rows.filter(r=>r.category).map(r=>r.metric?.step??-1));
        const strict=commandClassification(snapshot,latest);
        html+=`<section class="section-panel environment-panel"><div class="environment-heading"><h2>按指令分类的速度跟踪</h2><span class="badge readonly">训练瞬时统计 · 未滤波</span></div><p class="environment-note">${strict?'按实际指令分类；绝对值不超过1e-6的分量视为零。':'旧／未确认分类口径：未记录可识别的分类版本，保留日志分组；早期分组可能包含其他方向的近零指令，不能当作严格纯指令，无法从汇总日志重新分类。'} 环境数是日志时刻的数量，误差统计覆盖本轮有效控制步。原地转向和停站不展示平移MAPE；纯平移不展示转向MAPE。</p><div class="environment-table-wrap"><table class="environment-table command-tracking-table"><thead><tr><th>指令类别</th><th>当前环境数</th><th>平移 MAE<br>m/s</th><th>平移 MAPE<br>%</th><th>转向 MAE<br>rad/s</th><th>转向 MAPE<br>%</th><th>MAPE有效样本<br>平移／转向</th><th>日志轮次</th></tr></thead><tbody>`;
        for(const name of categories){
            const prefix='Metrics/command_tracking/'+name+'/';
            const count=values.get('Metrics/command_envs/'+name);
            const step=count?.step??Math.max(-1,...rows.filter(r=>r.category===name).map(r=>r.metric?.step??-1));
            const getRow=axis=>{
                const saved=rows.find(r=>r.tag===prefix+'tracking_mae_'+axis && r.metric?.step===step);
                if(saved)return saved;
                const samples=metric(prefix+'tracking_relative_samples_'+axis,step);
                return {metric:null,unit:axis==='xy'?'m/s':'rad/s',relativeTag:prefix+'tracking_mape_'+axis,
                    relativeApplicable:axis==='xy'?!['standing','turn_in_place'].includes(name):!['standing','forward','backward','lateral'].includes(name),
                    relativeReason:'该指令类别没有此方向的运动目标。',
                    relativeSamples:Number.isInteger(samples?.value)&&samples.value>=0?samples.value:null,relativeMetric:null};
            };
            const xy=getRow('xy'),yaw=getRow('yaw');
            const sample=row=>row.relativeApplicable===false?'—':row.relativeSamples==null?'未采集':number(row.relativeSamples,0);
            html+=`<tr><td>${esc(commandLabel(snapshot,name,step))}</td>${cell('Metrics/command_envs/'+name,'个',step)}${cell(prefix+'tracking_mae_xy','m/s',step)}${relativeCell(xy)}${cell(prefix+'tracking_mae_yaw','rad/s',step)}${relativeCell(yaw)}<td class="mono">${esc(sample(xy))} / ${esc(sample(yaw))}</td><td class="mono muted">${esc(step>=0?number(step,0):'—')}</td></tr>`;
        }
        html+='</tbody></table></div><p class="environment-note">瞬时误差包含步态摆动；原地转向的平移MAE是附带运动诊断，不是净漂移。净运动与滤波结果见“独立评估”。目标幅度至少0.05才计算MAPE；其有效样本范围可小于MAE。</p></section>';
    }

    const corridor=rows.filter(r=>r.tag.startsWith('Metrics/translation_corridor/'));
    if(corridor.length){
        const width=snapshot?.effective_config?.['env.rewards.pure_translation_corridor.params.half_width_m'];
        const boundary=cm=>{
            const tag='Metrics/translation_corridor/outside_'+cm+'cm_percent';
            const saved=corridor.find(r=>r.tag===tag);
            if(saved)return saved;
            const current=corridor.find(r=>r.tag.endsWith('/outside_fraction'));
            if(current && Number.isFinite(width) && Math.abs(width-cm/100)<1e-8)return {...current,label:`${cm===5?'原':'新'}边界 ±${cm} cm 越界比例`};
            return {tag,label:`${cm===5?'原':'新'}边界 ±${cm} cm 越界比例`,unit:'%',metric:null};
        };
        const shown=[boundary(5),boundary(15),...corridor.filter(r=>['samples','mean_abs_offset_m','max_abs_offset_m','mean_penalty_per_s'].includes(r.tag.split('/').at(-1)))];
        if(Number.isFinite(width) && ![.05,.15].some(v=>Math.abs(width-v)<1e-8))shown.push(...corridor.filter(r=>r.tag.endsWith('/outside_fraction')));
        html+=panel('条形区域越界统计',shown,'按有效纯平移控制步统计；同一指令使用固定中心线。超过15 cm的样本也计入超过5 cm。旧日志未记录的另一档显示未采集，不由平均距离反推。');
    }
    const window=rows.filter(r=>r.tag.startsWith('Metrics/window_displacement/'));
    html+=panel('位移窗口统计',window,'这是完整窗口的净运动统计，与上面的瞬时速度统计分开；仅使用日志已记录的窗口和口径。','metrics:window');
    const course=rows.filter(r=>r.group==='课程'||r.tag.startsWith('Metrics/recovery_teacher/'));
    html+=panel('课程与恢复统计',course,'来自所选记录；不使用当前任务源码补算历史判据。','metrics:course');
    html+=panel('回合终止统计',rows.filter(r=>r.group==='终止'),'保留原日志的计数与归一化口径。','metrics:terminations');
    const other=rows.filter(r=>r.group==='行为' && !r.tag.startsWith('Metrics/command_') && !r.tag.startsWith('Metrics/speed_band_envs/') && !r.tag.startsWith('Metrics/translation_corridor/') && !r.tag.startsWith('Metrics/window_displacement/') && !r.tag.startsWith('Metrics/recovery_teacher/') && (!r.axis || /\/error_vel_(xy|yaw)$/.test(r.tag)));
    html+=panel('任务行为与步态诊断',other,'各任务按实际记录的字段展示，未记录的能力不套用本次行走任务的指标。',categories.length?'metrics:other':null);
    const raw=(snapshot?.metrics||[]).filter(m=>(m.tag.startsWith('Metrics/')&&!m.tag.startsWith('Metrics/independent_'))||m.tag.startsWith('Curriculum/')||m.tag.startsWith('Episode_Termination/')).sort((a,b)=>a.tag.localeCompare(b.tag));
    if(raw.length)html+=`<section class="section-panel environment-panel"><details data-environment-section="metrics:raw"><summary class="environment-section-summary">原始日志诊断 <small>${raw.length} 项</small></summary><p class="environment-note">保留原始tag与原始数值；MAPE的原始值为比例（例如2.25即225%）。旧分类中的原地转向平移MAPE仅在这里保留，不作为转向质量指标。不同轮次各自标明，不拼接或重算。</p><div class="environment-table-wrap"><table class="environment-table"><thead><tr><th>原始指标</th><th>原始数值</th><th>日志轮次</th></tr></thead><tbody>${raw.map(m=>`<tr><td class="mono">${esc(m.tag)}</td>${cell(m.tag)}<td class="mono">${esc(number(m.step,0))}</td></tr>`).join('')}</tbody></table></div></details></section>`;
    return html;
}
function stageDetails(course, snapshot) {
    const current = courseState(course, snapshot);
    const active = course.stages.find(s => s.index === current.index);
    let rows = '';
    if (course.stages.length) rows = `<div class="environment-table-wrap"><table class="environment-table stage-table"><thead><tr><th>阶段</th><th>推进条件</th><th>具体内容</th></tr></thead><tbody>${course.stages.map(s => `<tr ${s.index === current.index ? 'class="active-course-stage" aria-current="step"' : ''}><td>阶段 ${s.index}${s.index === current.index ? ' <span class="badge readonly">当前</span>' : ''}</td><td>${stageTrigger(course,s)}</td><td title="${esc(s.path + '\n' + (s.source || '来源未保存'))}">${stageValues(course,s.values)}</td></tr>`).join('')}</tbody></table></div>`;
    else rows = `<p class="environment-note">${course.kind === 'indexed' ? '该记录未保存阶段内容；保留日志中的阶段编号。' : '本课程由函数自适应更新，没有保存固定阶段表。'}</p><div class="course-stage-values">${esc(format(course.params))}</div>`;
    const note = active ? `日志值与阶段 ${active.index} 匹配；${course.stages.length === 1 ? '此配置只有一个固定阶段。' : '高亮该阶段对应的已保存内容。'}` : !current.metric ? '未采集该课程的阶段日志；下表仅为配置计划。' : course.kind === 'indexed' && !course.stages.length ? '阶段来自日志，未保存对应阶段配置，不使用当前源码补齐。' : '日志返回值暂不能唯一对应阶段，保留原始值，不按训练轮次猜测阶段。';
    const triggerNote = course.kind === 'indexed' ? '当前阶段来自所选记录的 stage 日志（从 0 开始编号），页面从阶段 1 开始显示。成功率阶段需满足该记录保存的各姿态阈值、样本量与连续合格窗口条件。' : '触发步数指任务控制步，不乘并行环境数；轮次仅按保存的 Rollout 长度折算，课程通常在回合重置时更新。';
    return `<details class="course-detail" data-environment-section="course:${esc(course.name)}"><summary><span><strong>${esc(course.label)}</strong><small>${esc(course.name)}${course.target ? ' · ' + esc(course.target) : ''}</small></span><span class="course-detail-current">${esc(current.label)}<small title="${esc(metricSource(snapshot,course.metric_tag))}">${esc(withUnit(course.metric_label,course.unit==='ratio'?'%':course.unit))} ${esc(liveValue(current.metric,course.unit))}</small></span></summary><div class="course-detail-body"><p class="environment-note">${esc(note)}</p>${rows}<p class="environment-note course-trigger-note">${esc(triggerNote)}</p><p class="environment-note mono">${esc(course.function || '课程函数未保存')}</p></div></details>`;
}
function stageTrigger(course, stage) {
    if (course.kind !== 'indexed') return `<span class="mono">控制步 ${esc(course.comparison || '按课程函数判断')} ${esc(number(stage.step,0))}</span>${stage.nominal_iteration !== null ? `<small>约第 ${esc(number(stage.nominal_iteration,2))} 轮</small>` : ''}`;
    const values = stage.values;
    if (values.progression === 'iterations' && Number.isFinite(values.duration_iterations)) return `本阶段训练满 ${esc(number(values.duration_iterations,0))} 轮后推进`;
    if (values.progression === 'success') {
        const windows = values.required_windows ?? course.params.required_windows;
        return `各姿态成功率达标${Number.isFinite(windows) ? ' · 连续 ' + esc(number(windows,0)) + ' 个合格窗口' : ''}`;
    }
    return '按已保存的课程规则推进';
}
function stageValues(course, values) {
    if (course.kind === 'indexed') {
        const classes = ['站立','坐姿','前趴','左侧仰卧','右侧仰卧','平躺仰卧'];
        return `<div class="course-stage-values">${Object.entries(values).filter(([key])=>!['progression','duration_iterations','required_windows'].includes(key)).map(([key,value])=>{
            if (['probabilities','thresholds'].includes(key) && Array.isArray(value) && value.length === classes.length) return `<span>${esc(LABELS[key])} <code>${value.map((v,i)=>esc(classes[i] + ' ' + (Number.isFinite(v) ? format(v*100)+'%' : format(v)))).join(' · ')}</code></span>`;
            if (['head_ranges','body_ranges'].includes(key) && Array.isArray(value)) {
                const axes = key === 'head_ranges' ? ['颈 pitch','头 pitch','头 yaw','头 roll'] : ['x','y','z','roll','pitch','yaw'];
                return `<span>${esc(LABELS[key])} <code>${value.map((v,i)=>esc(withUnit(axes[i] || '轴 '+i,key==='body_ranges' && i<3 ? 'm':'rad')+' '+format(v))).join(' · ')}</code></span>`;
            }
            const unit = {push_velocity:'m/s',back_min_deg:'°',zero_command_prob:'%'}[key] || '';
            return `<span>${esc(withUnit(LABELS[key] || key,unit))} <code>${esc(format(key === 'zero_command_prob' && Number.isFinite(value) ? value*100 : value))}</code></span>`;
        }).join('')}</div>`;
    }
    if (course.function.endsWith('.pose_command_range_curriculum') && Array.isArray(values.ranges)) {
        const axes = course.target === 'head_pose' ? ['颈 pitch', '头 pitch', '头 yaw', '头 roll'] : ['x','y','z','roll','pitch','yaw'];
        return `<div class="course-stage-values">${values.ranges.map((v,i) => `<span>${esc(withUnit(axes[i] || '轴 '+i,course.target==='body_pose' && i<3 ? 'm' : 'rad'))} <code>${esc(format(v))}</code></span>`).join('')}</div>`;
    }
    return `<div class="course-stage-values">${Object.entries(values).map(([key,value]) => `<span>${esc(withUnit(LABELS[key] || key,['range','velocity_range','lin_vel_range'].includes(key) && course.unit!=='ratio' ? course.unit : key==='ang_vel_range' ? 'rad/s' : ''))} <code>${esc(format(value))}</code></span>`).join('')}</div>`;
}
function terrainPanel(environment) {
    const terrain = environment.terrain;
    const kind = {plane:'平地',generator:'生成地形',mesh:'网格地形',hfield:'高度场'}[terrain.type] || terrain.type || '地形类型未保存';
    return `<section class="section-panel environment-panel"><div class="environment-heading"><h2>地形与运行条件</h2><span class="badge readonly">${esc(kind)}</span></div>${terrain.type==='plane' ? '<p class="environment-note">平面地形，不配置生成地形的粗糙程度。</p>' : '<p class="environment-note">下方为保存的难度与粗糙范围；实际地形等级见课程日志。</p>'}${fields(terrain.fields)}${terrain.roughness.map(t => `<div class="environment-subsection"><h3>${esc(t.name)}</h3>${fields(t.fields)}</div>`).join('')}${fields(environment.timing)}</section>`;
}
function commandsPanel(environment) {
    return `<section class="section-panel environment-panel"><div class="environment-heading"><h2>任务内容与目标范围</h2></div><p class="environment-note">${environment.curricula.some(c=>c.target && environment.commands.some(t=>t.name===c.target)) ? '这里是保存的初始命令配置；课程改变的目标范围在阶段表与实时值中核对。' : '这里是保存的任务命令配置。'}</p>${environment.commands.length ? environment.commands.map(c=>`<div class="environment-subsection"><h3>${esc(c.label)} <small class="mono muted">${esc(c.name)}</small></h3>${fields(c.fields)}</div>`).join('') : '<p class="environment-empty">未保存命令配置。</p>'}</section>`;
}
function eventPanel(environment) {
    return `<section class="section-panel environment-panel"><details data-environment-section="events"><summary class="environment-section-summary">扰动与随机化 <small>${environment.events.length} 项</small></summary><p class="environment-note">配置范围与采样频率；实际执行的单次扰动值若未写日志，不作为实测值显示。</p>${environment.events.map(e=>`<div class="environment-subsection"><h3>${esc(e.label)} <small class="mono muted">${esc(e.name)}</small><span class="environment-mode">${esc({reset:'重置时',startup:'初始化时',interval:'周期触发'}[e.mode]||e.mode||'时机未保存')}${e.interval ? ' · 间隔（s）' + esc(format(e.interval)) : ''}</span></h3>${fields(e.fields)}</div>`).join('')||'<p class="environment-empty">未保存事件配置。</p>'}</details><details data-environment-section="terminations"><summary class="environment-section-summary">任务结束条件 <small>${environment.terminations.length} 项</small></summary>${environment.terminations.map(t=>`<div class="environment-subsection"><h3>${esc(t.label)} <small class="mono muted">${esc(t.name)}</small><span class="environment-mode">${t.time_out ? '到时 / 截断' : '终止条件'}</span></h3>${t.fields.length ? fields(t.fields) : '<p class="environment-note">由该任务的终止函数判断。</p>'}</div>`).join('')||'<p class="environment-empty">未保存终止条件。</p>'}</details></section>`;
}
function environmentPage(context) {
    const {environment,snapshot,origin} = context;
    if (!environment?.available) return `<section class="section-panel environment-panel"><h2>环境与课程</h2><p class="environment-empty">${esc(state.metricsError || (state.metricsLoading && state.run ? '正在读取所选记录的环境快照…' : state.run ? '该记录未保存可读取的环境配置，不使用当前任务默认值填充。' : state.configLoading ? '正在读取当前任务配置…' : '该任务暂无可读取的环境配置。'))}</p></section>`;
    return `<div class="environment-source"><span class="badge ${origin==='saved' ? 'readonly':'stale'}">${origin==='saved' ? '所选记录 · 保存的环境配置' : '当前任务源码配置 · 尚无记录'}</span><span>${esc(environment.source_files.join(' · ')||'来源未保存')}</span></div>${currentMetrics(environment,snapshot)}<section class="section-panel environment-panel course-panel"><div class="environment-heading"><h2>课程与阶段</h2><span class="muted small">${environment.curricula.length} 项</span></div>${environment.curricula.length ? environment.curricula.map(c=>stageDetails(c,snapshot)).join('') : '<p class="environment-empty">该任务未配置课程；命令与扰动使用下方保存的固定配置。</p>'}</section><div class="environment-config-grid">${terrainPanel(environment)}${commandsPanel(environment)}</div>${eventPanel(environment)}`;
}

export function overviewTabs() {
    const tab = state.overviewTab || 'summary';
    return `<div class="overview-tabs" role="tablist" aria-label="训练总览内容">${[['summary','训练状态'],['environment','环境与课程'],['evaluation','独立评估']].map(([key,label])=>`<button id="overview-tab-${key}" role="tab" aria-selected="${tab===key}" aria-controls="overview-panel-${key}" tabindex="${tab===key ? 0:-1}" data-overview-tab="${key}">${label}</button>`).join('')}</div>`;
}
export function setOverviewTab(tab, focus=false) {
    if (!['summary','environment','evaluation'].includes(tab)) return;
    state.overviewTab=tab;
    for (const key of ['summary','environment','evaluation']) {
        const button=document.querySelector('#overview-tab-'+key), panel=document.querySelector('#overview-panel-'+key);
        if(button){button.setAttribute('aria-selected',String(key===tab));button.tabIndex=key===tab ? 0:-1;}
        if(panel)panel.hidden=key!==tab;
    }
    if(focus)document.querySelector('#overview-tab-'+tab)?.focus();
    updateEnvironment();
}
export function updateEnvironment() {
    if(state.view!=='overview')return;
    const context=environmentContext(state), compact=document.querySelector('#overview-course-stage');
    if(compact){compact.innerHTML=courseCompact(context.environment,context.snapshot);compact.hidden=!compact.innerHTML;}
    const evaluation=document.querySelector('#overview-panel-evaluation');
    if(evaluation && !evaluation.hidden)updateEvaluation(context.snapshot);
    const host=document.querySelector('#overview-panel-environment');
    if(!host || host.hidden)return;
    const expanded=Array.from(host.querySelectorAll('details[open][data-environment-section]')).map(d=>d.dataset.environmentSection);
    host.innerHTML=environmentPage(context);
    for(const name of expanded)host.querySelector(`[data-environment-section="${CSS.escape(name)}"]`)?.setAttribute('open','');
}
