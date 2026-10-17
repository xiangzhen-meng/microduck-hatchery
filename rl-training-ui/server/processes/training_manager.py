"""Durable per-GPU FIFO. Own handles/identity only; page/server exit never stops training."""
import json,os,signal,subprocess,threading,time,uuid
from pathlib import Path
from adapters.process_inventory import process_identity
from server.domain import ApiError
ROOT=Path(__file__).resolve().parents[2]
TERMINAL={'completed','failed','stopped','cancelled'}

class TrainingManager:
    def __init__(self,repository,enabled=False):
        self.repository=repository;self.enabled=enabled;self.lock=threading.RLock();self.closed=threading.Event();self.thread=None;self.handles={}
        self.directory=repository.directory/'training'
    def worker_command(self,job,request):
        return ['/home/renatus/mjlab/mjlab.sh',job['repo_path'],'python','-u',str(ROOT/'workers/training/main.py'),str(request)]
    def _save(self,jobs):self.repository.write('training_jobs',jobs)
    def start(self):
        with self.lock:
            if not self.thread or not self.thread.is_alive():
                self.closed.clear();self.thread=threading.Thread(target=self._loop,daemon=True);self.thread.start()
    def enqueue(self,spec,request_id):
        if not self.enabled:raise ApiError(403,'training_disabled','服务未启用训练启动')
        with self.lock:
            jobs=self.repository.read('training_jobs',[])
            previous=next((j for j in jobs if j['workspace_id']==spec['workspace_id'] and j['request_id']==request_id),None)
            if previous:return previous
            if sum(j['status'] not in TERMINAL for j in jobs)>=100:raise ApiError(409,'queue_full','训练队列已满')
            job=dict(spec,job_id='train-'+uuid.uuid4().hex,request_id=request_id,status='queued',created_at=time.time(),pid=None,start_ticks=None,started_at=None,ended_at=None,progress={},message='等待所选 GPU 的 Web 训练槽位',stop_requested=False)
            directory=self.directory/job['job_id'];directory.mkdir(parents=True,exist_ok=False)
            (directory/'request.json').write_text(json.dumps(job,ensure_ascii=False,indent=2))
            combined=jobs+[job]
            live=[j for j in combined if j['status'] not in TERMINAL or self.identity(j)]
            history=[j for j in combined if j not in live][-200:]
            self._save(sorted(live+history,key=lambda j:j['created_at']));self.start();return job
    def identity(self,job):
        current=process_identity(job.get('pid')) if job.get('pid') else None
        if not current or current['start_ticks']!=job.get('start_ticks'):return None
        expected=str(self.directory/job['job_id']/'request.json')
        return current if expected in current['args'] else None
    def refresh(self):
        with self.lock:
            for child in self.handles.values():child.poll()
            jobs=self.repository.read('training_jobs',[]);changed=False
            for job in jobs:
                if job['status'] in TERMINAL:continue
                p=self.directory/job['job_id']/'progress.json'
                if p.exists():
                    try:
                        data=json.loads(p.read_text())
                        for key in ('status','started_at','ended_at','progress','message'):
                            if key in data and job.get(key)!=data[key]:job[key]=data[key];changed=True
                    except (OSError,ValueError):pass
                if job.get('stop_requested') and job['status'] not in TERMINAL:job['status']='stopping';changed=True
                if job.get('pid') and not self.identity(job) and job['status'] not in TERMINAL:
                    handle=self.handles.get(job['job_id']);code=handle.poll() if handle else None
                    job.update(status='stopped' if job.get('stop_requested') else 'failed',ended_at=time.time(),message='已停止' if job.get('stop_requested') else f'训练进程已退出，请查看运行日志（exit={code}）');changed=True
                elif job['status']=='starting' and not job.get('pid'):
                    job.update(status='failed',ended_at=time.time(),message='启动过程被中断；不会自动重复训练');changed=True
            if changed:self._save(jobs)
            return jobs
    def _tick(self):
        jobs=self.refresh();busy={j['gpu_uuid'] for j in jobs if j['status'] not in TERMINAL|{'queued'} or self.identity(j)}
        for job in jobs:
            if job['status']=='stopping' and self.identity(job):
                elapsed=time.time()-job.get('stop_at',time.time())
                try:
                    if elapsed>30:os.kill(job['pid'],signal.SIGKILL)
                    elif elapsed>15:os.kill(job['pid'],signal.SIGTERM)
                except ProcessLookupError:pass
            if not self.enabled or job['status']!='queued' or job['gpu_uuid'] in busy:continue
            job.update(status='starting',message='加载任务及训练配置',started_at=time.time());self._save(jobs)
            try:
                directory=self.directory/job['job_id'];env=os.environ.copy();env.update(PYTHONDONTWRITEBYTECODE='1',CUDA_VISIBLE_DEVICES=job['gpu_uuid'],MUJOCO_GL='egl',MUJOCO_EGL_DEVICE_ID='0',WANDB_MODE='disabled',PYTHONUNBUFFERED='1',WARP_CACHE_PATH=str(directory/'warp-cache'))
                env.pop('RANK',None);env.pop('LOCAL_RANK',None);env.pop('WORLD_SIZE',None)
                with (directory/'stdout.log').open('ab',buffering=0) as output:
                    child=subprocess.Popen(self.worker_command(job,directory/'request.json'),cwd=job['repo_path'],env=env,stdin=subprocess.DEVNULL,stdout=output,stderr=subprocess.STDOUT,start_new_session=True,close_fds=True)
                self.handles[job['job_id']]=child;identity=process_identity(child.pid)
                job.update(pid=child.pid,start_ticks=identity['start_ticks'] if identity else None);busy.add(job['gpu_uuid'])
            except Exception as exc:job.update(status='failed',ended_at=time.time(),message=str(exc)[:500])
            self._save(jobs)
    def _loop(self):
        while not self.closed.wait(1):
            try:
                with self.lock:self._tick()
            except Exception as exc:print('训练队列异常：',str(exc),flush=True)
    def stop(self,job_id):
        with self.lock:
            jobs=self.refresh();job=next((j for j in jobs if j['job_id']==job_id),None)
            if not job:raise ApiError(404,'training_missing','训练任务不存在')
            if job['status'] in TERMINAL or job.get('stop_requested'):return job
            if job['status']=='queued':job.update(status='cancelled',ended_at=time.time(),message='已取消排队')
            else:
                job.update(stop_requested=True,stop_at=time.time(),status='stopping',message='等待训练进程退出')
                if self.identity(job):os.kill(job['pid'],signal.SIGINT)
            self._save(jobs);return job
    def log(self,job_id):
        path=self.directory/job_id/'stdout.log'
        if not path.is_file():return ''
        with path.open('rb') as stream:stream.seek(max(0,path.stat().st_size-32768));return stream.read().decode(errors='replace')
    def close(self):
        self.closed.set()
        if self.thread:self.thread.join(timeout=2)
