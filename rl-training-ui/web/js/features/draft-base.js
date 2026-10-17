import { state, dirty, defaultValue } from '../state.js';
const valid=(field,value)=>field.type==='string'?typeof value==='string':typeof value==='number'&&Number.isFinite(value)&&(field.type!=='integer'||Number.isInteger(value))&&(field.minimum==null||value>=field.minimum)&&(field.maximum==null||value<=field.maximum);
export function applyDraftBase(snapshot, saved){
    const cfg=state.config;if(!cfg||(!saved&&(cfg.editorBase||dirty())))return false;
    if(!saved&&(!snapshot||snapshot.task_id!==cfg.task_id||snapshot.workspace_id!==state.workspace.workspace_id))return false;
    const values=saved?.values||snapshot.effective_config||{},applied={};
    for(const field of cfg.fields){const value=values[field.path];if(valid(field,value)){field.default_value=value;applied[field.path]=value;}}
    for(const reward of cfg.rewards){
        const path='env.rewards.'+reward.name+'.weight',weight=values[path];
        if(typeof weight==='number'&&Number.isFinite(weight)){reward.weight=weight;applied[path]=weight;}
        for(const [key,previous] of Object.entries(reward.params)){
            const path='env.rewards.'+reward.name+'.params.'+key,value=values[path];
            if(typeof previous==='number'&&typeof value==='number'&&Number.isFinite(value)){reward.params[key]=value;applied[path]=value;}
        }
    }
    const job=state.trainingJobs?.find(j=>j.run_id===snapshot?.run_id && j.workspace_id===state.workspace.workspace_id && j.task_id===cfg.task_id);
    const gpu=values['training.gpu_index']??job?.gpu_index;
    if(state.trainingGpu==null&&Number.isInteger(gpu)&&gpu>=0)state.trainingGpu=gpu;
    cfg.editorBase={run_id:saved?.run_id||snapshot.run_id,label:saved?.label||state.run?.title||snapshot.policy_name||'本任务记录',values:applied};
    cfg.source_notice='自动沿用 '+cfg.editorBase.label+' 保存的训练参数；未保存项保持当前源码配置。';
    return true;
}
export function trainingOverrides(){
    const cfg=state.config,result={};if(!cfg)return result;
    const original=state.registeredConfig;
    if(original){
        for(const field of original.fields){const value=defaultValue(field.path);if(value!==field.default_value)result[field.path]=value;}
        for(const reward of original.rewards){
            const path='env.rewards.'+reward.name+'.weight',value=defaultValue(path);if(value!==reward.weight)result[path]=value;
            for(const [key,value] of Object.entries(reward.params))if(typeof value==='number'){
                const path='env.rewards.'+reward.name+'.params.'+key,current=defaultValue(path);if(current!==value)result[path]=current;
            }
        }
    }
    return {...result,...state.overrides};
}
