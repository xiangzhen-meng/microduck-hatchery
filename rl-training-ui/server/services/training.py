"""Training validation, queue enrichment and explicit record association."""
import copy,json,os,re,time
from pathlib import Path
from adapters.process_inventory import gpu_inventory,training_processes
from adapters.source_revision import source_revision
from adapters.training_timing import refresh_timing
from server.domain import ApiError,validate_value

class TrainingService:
    def __init__(self,workspaces,catalog,runs,drafts,manager):
        self.workspaces=workspaces;self.catalog=catalog;self.runs=runs;self.drafts=drafts;self.manager=manager;self.repository=workspaces.repository;self.device_cache=None
    def devices(self):
        if not self.device_cache or time.monotonic()-self.device_cache[0]>5:self.device_cache=(time.monotonic(),gpu_inventory())
        return dict(self.device_cache[1],training_enabled=self.manager.enabled)
    def preflight(self,wid,data):
        w=self.workspaces.get(wid)
        if not self.manager.enabled:raise ApiError(403,'training_disabled','服务未启用训练启动')
        if w['source']!='workspace':raise ApiError(422,'fixture_readonly','示例工作区不能启动训练，请选择自己的源码工作区')
        repo=Path(w['repo_path']).resolve()
        for protected in (Path('/home/renatus/microduck_sim'),Path('/home/renatus/mjlab')):
            if repo==protected or protected in repo.parents:raise ApiError(403,'protected_workspace','禁止在权威源或共享环境训练')
        if repo.stat().st_uid != os.getuid():raise ApiError(403,'foreign_workspace','只能在当前用户自己的工作区启动训练')
        cfg,overrides,notes=self.drafts.validate(wid,data)
        index=data.get('gpu_index')
        if type(index)!=int:raise ApiError(422,'gpu_required','请明确选择 GPU 位置')
        device=next((d for d in self.devices()['devices'] if d['index']==index),None)
        if not device:raise ApiError(422,'gpu_missing','所选 GPU 不存在或设备查询不可用')
        values={f['path']:f['default_value'] for f in cfg['fields']};values.update(overrides)
        if not isinstance(values.get('agent.run_name'),str) or not values['agent.run_name'].strip():raise ApiError(422,'policy_name_required','请输入策略名称')
        for key in ('agent.max_iterations','env.scene.num_envs','agent.num_steps_per_env'):
            if type(values.get(key))!=int or values[key]<1:raise ApiError(422,'invalid_training_config','轮数、并行环境和 rollout 必须是正整数')
        if values.get('agent.algorithm.num_mini_batches',1)>values['env.scene.num_envs']*values['agent.num_steps_per_env']:raise ApiError(422,'invalid_batch','Mini-batch 数不能超过 rollout 样本数')
        values['training.gpu_index']=index
        base=repo/'logs/rsl_rl/web';resolved=base.resolve()
        if repo not in resolved.parents:raise ApiError(403,'unsafe_log_path','训练日志目录不能通过符号链接指向工作区外')
        return {'workspace_id':wid,'workspace_name':w['name'],'repo_path':str(repo),'task_id':cfg['task_id'],'policy_name':values['agent.run_name'],'base_config_revision':cfg['config_revision'],'source_revision':source_revision(repo),'overrides':copy.deepcopy(overrides),'field_definitions':cfg['fields'],'requested_config':values,'notes':notes,'gpu_index':index,'gpu_uuid':device['uuid'],'gpu_name':device['name'],'num_envs':values['env.scene.num_envs'],'planned_iterations':values['agent.max_iterations'],'log_base':str(resolved),'algorithm':cfg['algorithm'],'mode':'fresh','logger':'tensorboard'}
    def create(self,wid,data):
        request_id=data.get('request_id')
        if not isinstance(request_id,str) or not re.fullmatch(r'[a-zA-Z0-9-]{16,80}',request_id):raise ApiError(422,'request_id_required','训练启动需要唯一请求标识')
        # Retry an accepted click never creates a second job, even if source changed afterwards.
        old=next((j for j in self.repository.read('training_jobs',[]) if j['workspace_id']==wid and j['request_id']==request_id),None)
        if old:return self.public(old)
        return self.public(self.manager.enqueue(self.preflight(wid,data),request_id))
    def public(self,job):
        result={k:v for k,v in job.items() if k not in ('field_definitions','overrides','source_revision','stop_requested','start_ticks','log_base')}
        result['can_stop']=result.get('source','web')=='web' and job['status'] not in ('completed','failed','stopped','cancelled')
        result.setdefault('source','web');result.setdefault('run_id',None)
        manifest=Path(job.get('run_path',''))/'manifest.json'
        if job.get('run_path') and manifest.is_file():
            try:result['run_id']=json.loads(manifest.read_text()).get('run_id')
            except (OSError,ValueError):pass
        return result
    def list(self):
        jobs=self.manager.refresh();result=[]
        for job in jobs:
            item=self.public(job)
            path=self.manager.directory/job['job_id']/'progress.json'
            try:
                progress=json.loads(path.read_text());item['run_path']=progress.get('run_path');item['run_id']=progress.get('run_id')
            except (OSError,ValueError):pass
            item['progress']=dict(item.get('progress') or {})
            timing=item['progress'].get('timing')
            if not timing and item['status']=='running' and item.get('run_id'):
                try:timing=self.runs.snapshot(item['workspace_id'],item['run_id']).get('training_timing')
                except Exception:pass
            item['progress']['timing']=refresh_timing(timing)
            result.append(item)
        bindings=self.repository.read('external_training_bindings',{})
        for process in training_processes(self.workspaces.list()):
            if any(j.get('pid')==process['pid'] for j in jobs):continue
            key=f"external-{process['pid']}-{process['start_ticks']}";wid=process['workspace_id'];binding=bindings.get(key,{})
            run=next((r for r in self.runs.list(wid) if r['run_id']==binding.get('run_id')),None)
            if not run and process.get('log_path'):
                run=next((r for r in self.runs.list(wid) if r['run_path']==str((Path(process['cwd'])/process['log_path']).resolve()) and (not process.get('record_id') or r['run_id']==process['record_id'])),None)
            item={'job_id':key,'workspace_id':wid,'workspace_name':self.workspaces.get(wid)['name'],'source':'external','can_stop':False,'status':'running','pid':process['pid'],'task_id':process['task_id'] or (run and run['task_id']),'policy_name':process['policy_name'] or (run and run.get('policy_name')) or '外部训练进程','gpu_index':process.get('device'),'run_id':run and run['run_id'],'run_path':run and run['run_path'],'started_at':process['started_at'],'created_at':process['started_at'],'progress':{},'message':'只读识别，未接管进程；请关联对应日志' if not run else ('明确启动元数据关联' if process.get('metadata_source') and not binding else '人工确认的日志关联')}
            if run:
                try:
                    s=self.runs.snapshot(wid,run['run_id']);it=s['iteration'];item['progress']=dict(it,eta_seconds=None,estimated_end_at=None,timing=refresh_timing(s.get('training_timing')));item['requested_config']=s['effective_config']
                    points=s['history'];timed=[p for p in points if isinstance(p.get('wall_time'),(int,float))]
                    if len(timed)>=3 and it['completed_this_run'] is not None and it['planned_this_run']:
                        first,last=timed[0],timed[-1];delta=last['step']-first['step']
                        if delta>0 and time.time()-last['wall_time']<60:
                            eta=max(0,it['planned_this_run']-it['completed_this_run'])*(last['wall_time']-first['wall_time'])/delta
                            item['progress'].update(eta_seconds=eta,estimated_end_at=time.time()+eta)
                except Exception as exc:item['message']='日志暂不可读：'+str(exc)[:120]
            result.append(item)
        return {'jobs':sorted(result,key=lambda j:j['created_at'],reverse=True),'training_enabled':self.manager.enabled,'observed_at':time.time()}
    def stop(self,wid,jid):
        job=next((j for j in self.manager.refresh() if j['job_id']==jid and j['workspace_id']==wid),None)
        if not job:raise ApiError(404,'training_missing','只能停止 Web 创建的当前工作区任务')
        return self.public(self.manager.stop(jid))
    def bind(self,wid,jid,data):
        item=next((j for j in self.list()['jobs'] if j['job_id']==jid and j['workspace_id']==wid and j['source']=='external'),None)
        if not item:raise ApiError(404,'training_missing','外部训练进程已退出或不属于当前工作区')
        run=self.runs.get(wid,data.get('run_id'))
        if item['task_id'] and run['task_id'] and item['task_id']!=run['task_id']:raise ApiError(422,'task_mismatch','训练任务与所选记录不对应')
        with self.repository.lock:
            values=self.repository.read('external_training_bindings',{});values[jid]={'workspace_id':wid,'run_id':run['run_id']};self.repository.write('external_training_bindings',values)
        return {'job_id':jid,'run_id':run['run_id']}
    def log(self,wid,jid):
        if not any(j['job_id']==jid and j['workspace_id']==wid for j in self.manager.refresh()):raise ApiError(404,'training_missing','训练任务不存在')
        return {'job_id':jid,'text':self.manager.log(jid)}
