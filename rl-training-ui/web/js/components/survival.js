import { metricValue, metricSource, measured } from './provenance.js';
import { withUnit } from './dom.js';
export function survivalSummary(snapshot){
    const tag='Train/mean_episode_length',steps=metricValue(snapshot,tag),cfg=snapshot?.effective_config||{};
    const physics=cfg['env.sim.mujoco.timestep'],decimation=cfg['env.decimation'];
    const seconds=typeof physics==='number'&&physics>0&&typeof decimation==='number'&&decimation>0?physics*decimation:null;
    const tooltip=metricSource(snapshot,tag)+(seconds?`\n控制步 × 物理时间步（s）${physics} × 分频 ${decimation}`:'\n记录缺少控制时间步，保留原始控制步数');
    return {label:withUnit(seconds||steps==null?'平均存活时长':'平均回合长度',seconds||steps==null?'s':'步'),value:steps==null?'—':measured(seconds?steps*seconds:steps,seconds?2:0),sub:steps==null?'未记录平均回合长度':seconds?'平均回合时长 · 包含到时/失败结束':'控制步数 · 时间步未保存',tooltip};
}
