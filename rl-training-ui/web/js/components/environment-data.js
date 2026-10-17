import { matchesTask } from './provenance.js';
import { isEvaluationMetric } from './evaluation.js';

export function courseDefinition(course) {
    if (course.function !== 'mjlab_microduck.tasks.mdp.recovery_teacher_curriculum' || course.kind === 'indexed') return course;
    // Read the selected record's saved stages when an older server still sends
    // the generic dictionary-return description. No task source defaults.
    const saved = course.params?.stages;
    const stages = Array.isArray(saved) ? saved.flatMap((stage, position) =>
        stage && typeof stage === 'object' && !Array.isArray(stage) ? [{
            index: position + 1, step: null, nominal_iteration: null, values: stage,
            logged_value: position, path: `env.curriculum.${course.name}.params.stages`, source: course.source,
        }] : []) : [];
    return { ...course, kind: 'indexed', stages, comparison: null,
        metric_tag: `Curriculum/${course.name}/stage`, metric_label: '阶段编号（从 0 开始）', unit: '' };
}

function environmentDefinition(environment) {
    return environment ? { ...environment, curricula: (environment.curricula || []).map(courseDefinition) } : null;
}

export function environmentContext(state) {
    const taskId = state.view === 'run-detail' || (state.queueRun && state.run) ? state.run?.task_id ?? state.snapshot?.task_id ?? null : state.selectedTask || state.config?.task_id;
    const snapshot = matchesTask(state.snapshot, state.workspace?.workspace_id, taskId, state.run?.run_id) ? state.snapshot : null;
    // A selected historical record must never inherit today's source config.
    if (state.run) return { environment: environmentDefinition(snapshot?.environment), snapshot, origin: 'saved' };
    const config = state.registeredConfig;
    return { environment: config && config.task_id === taskId && config.workspace_id === state.workspace?.workspace_id ? environmentDefinition(config.environment) : null,
        snapshot: null, origin: 'registered' };
}

export function courseState(course, snapshot) {
    course = courseDefinition(course);
    const metric = snapshot?.metrics?.find(m => m.tag === course.metric_tag && m.quality === 'valid' && Number.isFinite(m.value));
    if (!metric) return { label: '阶段未采集', index: null, metric: null };
    if (course.kind === 'indexed') {
        if (!Number.isInteger(metric.value) || metric.value < 0) return { label: '阶段未确认', index: null, metric };
        const stage = course.stages.find(s => s.logged_value === metric.value);
        if (!stage && course.stages.length) return { label: '阶段未确认', index: null, metric };
        const name = stage?.values?.name || stage?.values?.label;
        return { label: `阶段 ${metric.value + 1}${course.stages.length ? ' / ' + course.stages.length : ''}${typeof name === 'string' ? ' · ' + name : ''}`,
            index: stage?.index ?? null, metric };
    }
    if (course.kind === 'adaptive') return { label: course.adaptive_stage_label ? course.adaptive_stage_label + ' ' + Number(metric.value.toFixed(2)) : '自适应课程', index: null, metric };
    const candidates = course.stages.filter(stage => Number.isFinite(stage.logged_value) &&
        Math.abs(stage.logged_value - metric.value) <= Math.max(1e-6, Math.abs(stage.logged_value) * 1e-5));
    if (candidates.length === 1) return { label: `阶段 ${candidates[0].index} / ${course.stages.length}`, index: candidates[0].index, metric };
    return { label: candidates.length > 1 ? '阶段未唯一确认' : '阶段未确认', index: null, metric };
}

const METRICS = {
    'error_vel_xy': ['平面速度跟随误差', 'm/s'],
    'error_vel_yaw': ['转向速度跟随误差', 'rad/s'],
    'angular_momentum_mean': ['角动量均值', ''],
    'air_time_mean': ['腾空时长均值', 's'],
    'peak_height_mean': ['离地高度均值', 'm'],
    'slip_velocity_mean': ['滑移速度均值', 'm/s'],
    'mean_action_acc': ['动作加速度均值', ''],
    'velocity_error': ['速度误差', ''], 'task_progress': ['任务进度', ''],
    'success_rate': ['成功率', ''], 'survival_rate': ['存活率', ''],
};
const TERMINATIONS = { time_out: '回合超时终止', fell_over: '跌倒终止', nan_state: '无效状态终止', out_of_terrain_bounds: '越界终止' };
export const COMMAND_LABELS = {standing:'停站',forward:'纯前进',backward:'纯后退',lateral:'纯侧移',turn_in_place:'原地转向',forward_turn:'前进转弯',backward_turn:'后退转弯',combined:'综合运动'};
const UNVERSIONED_COMMAND_LABELS = {...COMMAND_LABELS,standing:'停站组',forward:'前进组',backward:'后退组',lateral:'侧移组',turn_in_place:'原地转向组'};
const CORRIDOR_METRICS = {
    samples:['有效纯平移步样本','个'],outside_fraction:['当前边界越界比例','ratio'],
    outside_5cm_percent:['原边界 ±5 cm 越界比例','%'],outside_15cm_percent:['新边界 ±15 cm 越界比例','%'],
    mean_abs_offset_m:['平均横向偏离','m'],max_abs_offset_m:['最大横向偏离','m'],
    mean_cost:['平均原始惩罚量',''],weight:['条形区域奖励权重',''],mean_penalty_per_s:['平均惩罚率','分/秒'],
};
const WINDOW_METRICS = {
    completed_windows:['完整窗口数','个'],translation_windows:['平移窗口数','个'],turning_windows:['转向窗口数','个'],
    discarded_windows:['作废窗口数','个'],target_distance_m:['每窗目标净位移','m'],actual_distance_m:['每窗实际净位移','m'],
    along_progress:['沿指令位移进度','ratio'],cross_relative_error:['横向相对偏差','ratio'],
    displacement_relative_error:['净位移相对误差','ratio'],net_yaw_relative_error:['净转角相对误差','ratio'],
    heading_windows:['航向统计窗口数','个'],heading_mae_rad:['窗内平均航向偏差','rad'],score:['窗口平均得分',''],
    base_weight:['位移窗口基础权重',''],pure_translation_weight:['纯平移等效权重',''],
    initial_heading_windows:['初始航向统计窗口数','个'],initial_heading_mean_error_rad:['初始航向平均偏差','rad'],
    initial_heading_cost:['初始航向原始惩罚量',''],initial_heading_penalty_weight:['初始航向惩罚权重',''],
};
export function commandClassification(snapshot,step=null) {
    const marker=snapshot?.metrics?.find(m=>m.tag==='Metrics/command_classification/version');
    return marker?.quality==='valid' && marker.value===2 && (step===null || marker.step===step);
}
export function commandLabel(snapshot,category,step=null) {
    return (commandClassification(snapshot,step)?COMMAND_LABELS:UNVERSIONED_COMMAND_LABELS)[category] || category;
}
function trackingCompanion(row, values) {
    const name=row.tag?.split('/').at(-1), prefix=row.tag?.slice(0,row.tag.lastIndexOf('/')+1);
    const axis=name==='error_vel_xy'?'xy':name==='error_vel_yaw'?'yaw':name?.startsWith('tracking_mae_')?name.slice(13):null;
    if(!axis)return row;
    const relativeTag=prefix+'tracking_mape_'+axis, candidate=values.get(relativeTag);
    const samples=values.get(prefix+'tracking_relative_samples_'+axis), minimum=values.get(prefix+'tracking_relative_min_target_'+axis);
    const currentSamples=samples?.step===row.metric?.step && samples.quality==='valid' && Number.isInteger(samples.value) && samples.value>=0?samples.value:null;
    const category=row.tag?.startsWith('Metrics/command_tracking/')?row.tag.split('/')[2]:null;
    const noTranslation=['standing','turn_in_place'].includes(category) && axis!=='yaw';
    const noTurn=['standing','forward','backward','lateral'].includes(category) && axis==='yaw';
    const noAxis=(['forward','backward'].includes(category) && axis==='y') || (category==='lateral' && axis==='x');
    const relativeApplicable=!(noTranslation||noTurn||noAxis);
    return {...row,axis,category,relativeApplicable,
        relativeReason:relativeApplicable?null:'此类别没有该方向的运动目标；旧近零分类中的相对误差仅保留在原始诊断。',
        relativeTag,relativeMetric:relativeApplicable && row.metric?.quality==='valid' && candidate?.quality==='valid' && Number.isFinite(candidate.value) && candidate.value>=0 && candidate.step===row.metric.step && currentSamples!==0?candidate:null,
        relativeSamples:currentSamples,relativeMinimum:minimum?.step===row.metric?.step && minimum.quality==='valid' && Number.isFinite(minimum.value) && minimum.value>0?minimum.value:null};
}

export function coreMetrics(snapshot, environment) {
    const values = new Map((snapshot?.metrics || []).map(m => [m.tag, m]));
    const result = [];
    for (const course of environment?.curricula || []) {
        result.push({ tag: course.metric_tag, label: course.label + ' · ' + course.metric_label,
            unit: course.unit, metric: values.get(course.metric_tag) || null, group: '课程' });
    }
    for (const metric of values.values()) {
        if (!metric.tag.startsWith('Metrics/') || isEvaluationMetric(metric.tag)) continue;
        const name = metric.tag.split('/').at(-1);
        const prefix=metric.tag.slice(0,metric.tag.lastIndexOf('/')+1);
        if(name.startsWith('tracking_') && !name.startsWith('tracking_mae_'))continue;
        const replacement=values.get(prefix+'tracking_mae_'+(name==='error_vel_xy'?'xy':'yaw'));
        if((name==='error_vel_xy' || name==='error_vel_yaw') && replacement?.quality==='valid' && Number.isFinite(replacement.value) && replacement.step===metric.step)continue;
        const axis=name.startsWith('tracking_mae_')?name.slice(13):null;
        if(axis){const category=metric.tag.startsWith('Metrics/command_tracking/')?metric.tag.split('/')[2]:null;result.push({tag:metric.tag,label:(category?commandLabel(snapshot,category,metric.step)+' · ':'')+({xy:'平面',x:'x 方向',y:'y 方向',yaw:'yaw 方向'}[axis]||axis)+'速度跟踪 MAE',unit:axis==='yaw'?'rad/s':'m/s',metric,group:'行为'});continue;}
        if(metric.tag.startsWith('Metrics/command_envs/')){result.push({tag:metric.tag,label:commandLabel(snapshot,name,metric.step)+'指令环境数',unit:'个',metric,group:'行为'});continue;}
        const dictionary=metric.tag.startsWith('Metrics/translation_corridor/')?CORRIDOR_METRICS:
            metric.tag.startsWith('Metrics/window_displacement/')?WINDOW_METRICS:METRICS;
        const [label, unit] = dictionary[name] || [metric.tag.slice(8), ''];
        result.push({ tag: metric.tag, label, unit, metric, group: '行为' });
    }
    if (!result.some(r => r.group === '行为')) result.push({ tag: null, label: '任务行为指标', unit: '', metric: null, group: '行为' });
    for (const term of environment?.terminations || []) {
        const tag = 'Episode_Termination/' + term.name;
        result.push({ tag, label: TERMINATIONS[term.name] || term.label + '终止', unit: '', metric: values.get(tag) || null, group: '终止' });
    }
    // Preserve additional logged curriculum/termination metrics, including dict returns.
    for (const metric of values.values()) {
        if (metric.tag.startsWith('Curriculum/') || metric.tag.startsWith('Episode_Termination/')) {
            if (!result.some(r => r.tag === metric.tag)) result.push({ tag: metric.tag, label: metric.tag.split('/').slice(1).join(' / '), unit: '', metric,
                group: metric.tag.startsWith('Curriculum/') ? '课程' : '终止' });
        }
    }
    return result.map(r=>trackingCompanion(r,values));
}
