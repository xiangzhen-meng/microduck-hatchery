import { api } from '../api.js';
import { state } from '../state.js';
import { esc, toast } from '../components/dom.js';
import { queueRows, deviceOptions } from '../views/training.js';
import { enhanceSelects } from '../components/select.js';
import { refreshTiming, timingFromSnapshot } from '../components/training-speed.js';
export function createTraining({validDraft,payload,showJob,updateSnapshot,reloadConfig}){
    let polling=false,submitting=false,loadedRecord=null,attempt=null;
    async function refresh(){
        if(polling)return;polling=true;
        try{
            const data=await api.request('/training/jobs','GET',undefined,'training');
            for(const j of data.jobs)if(j.progress?.timing)j.progress.timing=refreshTiming(j.progress.timing,data.observed_at);
            state.trainingJobs=data.jobs;state.trainingError=null;queueRows();
            // Rolling frontend upgrades must not restart an active policy test.
            // Older queue endpoints still provide explicit run associations;
            // read their timing through the same cached, read-only snapshot.
            if(state.view==='overview'){
                const legacy=data.jobs.filter(j=>j.status==='running'&&j.run_id&&!j.progress?.timing);
                await Promise.allSettled(legacy.map(async j=>{
                    const snapshot=await api.request(api.workspace(j.workspace_id,`/runs/${encodeURIComponent(j.run_id)}/snapshot`),'GET',undefined,'training');
                    if(snapshot.workspace_id!==j.workspace_id||snapshot.run_id!==j.run_id)return;
                    const timing=timingFromSnapshot(snapshot,data.observed_at);
                    if(timing)j.progress={...j.progress,timing};
                }));
                if(legacy.length)queueRows();
            }
            const job=data.jobs.find(j=>j.job_id===state.selectedJob);
            if(state.view==='overview'&&job){
                if(job.run_id && loadedRecord!==job.run_id && state.run?.run_id!==job.run_id){loadedRecord=job.run_id;await showJob(job);}
                else updateSnapshot();
            }
        }catch(error){if(error.name!=='AbortError'){state.trainingError=error.message;queueRows();}}
        finally{polling=false;}
    }
    async function devices(){
        try{state.trainingDevices=await api.request('/training/devices','GET',undefined,'training');deviceOptions();enhanceSelects(document.querySelector('.training-launch'));}
        catch(error){if(error.name!=='AbortError'){state.trainingDevices={devices:[],notice:error.message,training_enabled:false};deviceOptions();}}
    }
    function rendered(){queueRows();deviceOptions();if(state.view==='drafts')void devices();}
    document.addEventListener('change',event=>{
        if(event.target.id==='training-gpu'){state.trainingGpu=event.target.value===''?null:Number(event.target.value);deviceOptions();enhanceSelects(document.querySelector('.training-launch'));}
    });
    document.addEventListener('click',async event=>{
        const button=event.target.closest('[data-training]');if(!button)return;
        const action=button.dataset.training,job=state.trainingJobs?.find(j=>j.job_id===button.dataset.job);
        try{
            if(action==='reload-config') await reloadConfig();
            if(action==='refresh'){await refresh();if(state.view==='drafts')await devices();}
            if(action==='select'&&job){loadedRecord=job.run_id;await showJob(job);}
            if(action==='start'){
                if(submitting||!validDraft())return;
                if(state.trainingGpu==null)return toast('请明确选择 GPU。');
                const wid=state.workspace.workspace_id;
                const config=structuredClone({...payload(),gpu_index:state.trainingGpu});
                const fingerprint=JSON.stringify([wid,config]);
                if (!attempt || attempt.fingerprint!==fingerprint) attempt={fingerprint,sent:{...config,request_id:crypto.randomUUID()}};
                const sent=attempt.sent;
                submitting=true;state.trainingStarting=true;deviceOptions();
                try{
                    const created=await api.request(api.workspace(wid,'/training/jobs'),'POST',sent,'training-submit');
                    attempt=null;toast('训练已加入队列。');await refresh();await showJob(created);
                }finally{submitting=false;state.trainingStarting=false;deviceOptions();}
            }
            if(action==='stop'&&job){
                button.disabled=true;
                await api.request(api.workspace(job.workspace_id,`/training/jobs/${encodeURIComponent(job.job_id)}/stop`),'POST',{},'training');await refresh();
            }
            if(action==='log'&&job){
                const data=await api.request(api.workspace(job.workspace_id,`/training/jobs/${encodeURIComponent(job.job_id)}/log`),'GET',undefined,'training');
                const dialog=document.querySelector('#training-dialog');dialog.innerHTML=`<div class="dialog-header"><h2>${esc(job.policy_name)} · 运行日志</h2><button class="icon-button" data-training="close" aria-label="关闭">×</button></div><pre class="training-log">${esc(data.text||'尚无终端输出')}</pre>`;dialog.showModal();
            }
            if(action==='bind'&&job){
                const runs=await api.request(api.workspace(job.workspace_id,'/runs'),'GET',undefined,'training');
                const eligible=runs.filter(r=>!job.task_id||!r.task_id||r.task_id===job.task_id);
                const dialog=document.querySelector('#training-dialog');dialog.innerHTML=`<div class="dialog-header"><h2>关联外部训练日志</h2><button class="icon-button" data-training="close" aria-label="关闭">×</button></div><p class="muted">确认 PID ${job.pid} 的日志目录。关联仅保存于 Web，不修改原日志。</p><form id="training-bind-form" data-job="${esc(job.job_id)}"><label for="training-bind-run">${esc(job.task_id||'任务 ID 未记录')}</label><select id="training-bind-run" required><option value="">选择确实对应的记录</option>${eligible.map(r=>`<option value="${esc(r.run_id)}" data-description="${esc(r.run_path)}">${esc(r.title)}</option>`).join('')}</select><div class="dialog-actions"><button class="button primary" type="submit">保存关联</button></div></form>`;enhanceSelects(dialog);dialog.showModal();
            }
            if(action==='close')button.closest('dialog').close();
        }catch(error){toast(error.message);button.disabled=false;}
    });
    document.addEventListener('submit',async event=>{
        if(event.target.id!=='training-bind-form')return;event.preventDefault();
        const job=state.trainingJobs.find(j=>j.job_id===event.target.dataset.job);
        try{await api.request(api.workspace(job.workspace_id,`/training/jobs/${encodeURIComponent(job.job_id)}/record`),'POST',{run_id:document.querySelector('#training-bind-run').value},'training');event.target.closest('dialog').close();await refresh();}
        catch(error){toast(error.message);}
    });
    void refresh();const timer=setInterval(refresh,5000);
    window.addEventListener('pagehide',()=>clearInterval(timer));
    return {rendered,refresh};
}
