import { esc, number } from './dom.js';
import { measured, metricSource } from './provenance.js';

const PREFIX='Metrics/independent_velocity/';
export const WALKING_CATEGORIES=[['standing','停站'],['forward','纯前进'],['backward','纯后退'],['lateral','纯侧移'],
    ['turn_in_place','原地转向'],['forward_turn','前进转弯'],['backward_turn','后退转弯'],['combined','综合运动']];
export const isWalkingEvaluation=(snapshot,report)=>report?.kind==='walking' || snapshot?.task_id==='Mjlab-Velocity-Flat-XgoDuck-Teacher';
const valid=m=>m?.quality==='valid'&&Number.isFinite(m.value);

export function walkingEvaluationData(snapshot,report=null){
    const metrics=new Map((snapshot?.metrics||[]).map(m=>[m.tag,m]));
    const anchor=metrics.get(PREFIX+'overall/no_termination_rate');
    const step=report?.iteration??(valid(anchor)?anchor.step:null);
    const metric=(name,key)=>{
        if(report){
            const value=(name==='overall'?report.overall:report.classes?.[name])?.[key];
            return Number.isFinite(value)?{value,step,quality:'valid'}:null;
        }
        const m=metrics.get(PREFIX+name+'/'+key);
        return valid(m)&&m.step===step?m:null;
    };
    return {step,metric,active:metrics.get('Metrics/independent_evaluation/background_active'),
        queued:metrics.get('Metrics/independent_evaluation/queued_checkpoints'),failed:metrics.get(PREFIX+'evaluation_failed')};
}

export function walkingEvaluationPanel(snapshot,{report=null,history=null,selected='',loading=false,error='',warnings=[],emptyMessage=''}={}){
    const data=walkingEvaluationData(snapshot,report);
    const value=(name,key)=>data.metric(name,key)?.value??null;
    const percent=v=>v===null?'无有效样本':measured(v*100,2)+'%';
    const date=v=>v?new Date(v).toLocaleString('zh-CN',{hour12:false,timeZone:'Asia/Shanghai'}):'未采集';
    const picker=`<div class="evaluation-history-controls"><label for="evaluation-history-select">行走评估历史</label><select id="evaluation-history-select" ${history?.length?'':'disabled'}>
        ${history?.length ? history.map((item,index)=>`<option value="${item.iteration}" ${selected===String(item.iteration)||selected===''&&index===0?'selected':''}>${esc(item.checkpoint)} · ${esc(date(item.completed_at))}</option>`).join('') : `<option value="">${loading?'读取中…':'暂无评估'}</option>`}</select>
        <button class="link-button" id="evaluation-history-refresh" ${loading?'disabled':''}>${loading?'读取中…':'刷新历史'}</button></div>`;
    let html=`<section class="section-panel environment-panel"><div class="environment-heading"><h2>独立行走评估</h2><span class="badge readonly">${esc(data.step===null?'尚无完成结果':'model_'+data.step+'.pt')}</span></div>${picker}
        ${error?`<p class="environment-note">${esc(error)}</p>`:''}${warnings.map(w=>`<p class="environment-note">${esc(w)}</p>`).join('')}`;
    if(data.step===null)return html+`<p class="environment-empty">${esc(emptyMessage || '暂无评估结果')}</p></section>`;
    html+=`<dl class="environment-facts"><div><dt>记录轮数</dt><dd>${esc(number(data.step,0))}</dd></div><div><dt>完整测试未提前终止比例</dt><dd>${esc(percent(value('overall','no_termination_rate')))}</dd></div>
        <div><dt>完整测试次数</dt><dd>${esc(number(value('overall','attempts'),0))}</dd></div><div><dt>结果写入时间</dt><dd>${esc(date(report?.completed_at))}</dd></div></dl>
        <p class="environment-note">未提前终止只说明通过本任务的终止检查，速度跟随是否准确看下面的误差。停站不计算相对误差；目标幅度低于 0.05 的样本不参与相对误差统计。</p></section>`;
    const cell=(name,key,format=v=>measured(v,4))=>{
        const m=data.metric(name,key);
        const source=report?`${snapshot.run_path}/evaluations/${report.filename}\nclasses.${name}.${key}\niteration ${data.step}`:m?metricSource(snapshot,PREFIX+name+'/'+key):'未采集';
        return `<td class="mono" title="${esc(source)}">${esc(m?format(m.value):'无有效样本')}</td>`;
    };
    const hasFiltered=WALKING_CATEGORIES.some(([name])=>
        data.metric(name,'steady_filtered_windows')!==null || data.metric(name,'full_filtered_windows')!==null);
    const windowSeconds=report?.criteria?.motion_filter_window_s ??
        snapshot?.effective_config?.env?.rewards?.window_displacement_tracking?.params?.window_s;
    const windowLabel=Number.isFinite(windowSeconds)&&windowSeconds>0?
        `${measured(windowSeconds,Number.isInteger(windowSeconds)?0:2)}秒窗口`:'完整窗口';
    const trackingTable=(part,title,filtered=false)=>{
        const prefix=part+(filtered?'_filtered_':'_');
        const countKeys=filtered?['translation_windows','turning_windows']:['xy_relative_samples','yaw_relative_samples'];
        const countLabel=filtered?'相对误差有效窗口数均值（平移／转向）':'相对误差有效步数均值（平移／转向）';
        return `<section class="section-panel environment-panel"><div class="environment-heading"><h2>${esc(title)}</h2></div><div class="environment-table-wrap"><table class="environment-table"><thead><tr><th>指令类别</th><th>测试次数</th><th>平面 MAE（m/s）</th><th>平面 MAPE</th><th>转向 MAE（rad/s）</th><th>转向 MAPE</th><th>${esc(countLabel)}</th></tr></thead><tbody>${WALKING_CATEGORIES.map(([name,label])=>
            `<tr><td>${esc(label)}</td>${cell(name,'attempts',v=>number(v,0))}${cell(name,prefix+'mae_xy')}${cell(name,prefix+'mape_xy',percent)}${cell(name,prefix+'mae_yaw')}${cell(name,prefix+'mape_yaw',percent)}<td class="mono">${esc(number(value(name,prefix+countKeys[0]),filtered?2:0))} / ${esc(number(value(name,prefix+countKeys[1]),filtered?2:0))}</td></tr>`).join('')}</tbody></table></div></section>`;
    };
    const rawTables=trackingTable('steady','原始瞬时跟踪：第1–8秒')+
        trackingTable('full','原始瞬时响应：第0–8秒');
    const rawSpeeds=`<section class="section-panel environment-panel"><div class="environment-heading"><h2>原始瞬时速率与测试完整性</h2></div><div class="environment-table-wrap"><table class="environment-table"><thead><tr><th>类别</th><th>目标／实际平面速度模长均值（m/s）</th><th>目标／实际 yaw 速度幅度均值（rad/s）</th><th>未提前终止比例</th></tr></thead><tbody>${WALKING_CATEGORIES.map(([name,label])=>
        `<tr><td>${esc(label)}</td><td class="mono">${esc(measured(value(name,'steady_target_speed_m_s'),3))} / ${esc(measured(value(name,'steady_actual_speed_m_s'),3))}</td><td class="mono">${esc(measured(value(name,'steady_target_yaw_abs_rad_s'),3))} / ${esc(measured(value(name,'steady_actual_yaw_abs_rad_s'),3))}</td>${cell(name,'no_termination_rate',percent)}</tr>`).join('')}</tbody></table></div>
        <p class="environment-note">速度模长／幅度本身不区分方向，方向偏差由 MAE／MAPE 反映。跌倒或提前终止的回合保留在测试次数和终止比例中。</p></section>`;
    if(hasFiltered){
        html+=`<section class="section-panel environment-panel"><div class="environment-heading"><h2>纯平移：方向保持与净速度</h2><span class="badge readonly">${esc(windowLabel)}滤波</span></div>
            <p class="environment-note">先用有方向的净位移、净转角求窗口平均，再计算误差。以下使用稳态完整窗口；连续纯平移保持起始航向参考，持续走偏仍会被记录。航向偏差是窗口平均值，不是测试结束时的角度。</p>
            <div class="environment-table-wrap"><table class="environment-table"><thead><tr><th>指令类别</th><th>目标净速率（m/s）</th><th>沿指令净速度（m/s）</th><th>横向净速度绝对值（m/s）</th><th>初始航向平均偏差（°）</th><th>未要求的净偏航速度绝对值（rad/s）</th></tr></thead><tbody>${WALKING_CATEGORIES.filter(([name])=>['forward','backward','lateral'].includes(name)).map(([name,label])=>
                `<tr><td>${esc(label)}</td>${cell(name,'steady_filtered_target_speed_m_s')}${cell(name,'steady_filtered_along_speed_m_s')}${cell(name,'steady_filtered_cross_speed_abs_m_s')}${cell(name,'steady_filtered_initial_heading_error_rad',v=>measured(v*180/Math.PI,2))}${cell(name,'steady_filtered_uncommanded_yaw_abs_rad_s')}</tr>`).join('')}</tbody></table></div></section>`;
        html+=trackingTable('steady',`稳态净运动跟踪：${windowLabel}滤波`,true);
        html+=`<p class="environment-note">稳态仅统计起点已越过初始1秒过渡期的完整窗口，末尾不足一个窗口的部分不参与计算。纯平移、原地转向和平移加转向分别列出；无有效相对误差样本时不显示为零。</p>`;
        html+=`<details class="section-panel environment-panel"><summary>查看完整响应的滤波指标</summary>${trackingTable('full',`完整响应：${windowLabel}滤波`,true)}</details>`;
        html+=`<details class="section-panel environment-panel"><summary>查看原始瞬时指标（未滤波，对照）</summary>${rawTables}${rawSpeeds}</details>`;
    }else{
        html+=`<section class="section-panel environment-panel"><h2>原始口径：此报告未记录滤波指标</h2><p class="environment-note">以下为原始瞬时结果，不能当作滤波后的净运动误差。已有报告不会从汇总值补算滤波数据。</p></section>${rawTables}${rawSpeeds}`;
    }
    html+=`<section class="section-panel environment-panel"><h2>本次评估设置</h2><p class="environment-note">64 环境、4 个固定种子，每类 256 次；确定性动作、正常观测噪声和域随机化，不额外外推。使用固定最终范围作对照：前进 0.50、后退 0.40、侧移 0.30 m/s，yaw 1.0 rad/s；这包含早期课程尚未训练到的速度。</p></section>`;
    return html;
}
