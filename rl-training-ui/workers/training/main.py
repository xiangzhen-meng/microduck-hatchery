"""Explicit native mjlab training worker. --prepare-only never creates an environment."""
import argparse, dataclasses, hashlib, json, math, os, signal, sys, time, traceback
from collections import deque
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from adapters.source_revision import source_revision
from adapters.training_timing import summarize_timing
from integration.run_manifest import begin_run, mark_state
from integration.tensorboard_service import start_tensorboard


def atomic(path, value):
    temporary = path.with_suffix('.pending')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))
    os.replace(temporary, path)


def plain(value):
    if dataclasses.is_dataclass(value) and not isinstance(value,type):
        return {f.name: plain(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, dict): return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)): return [plain(v) for v in value]
    if value is None or isinstance(value, (str, int, bool)): return value
    if isinstance(value, float): return value if math.isfinite(value) else None
    if callable(value): return getattr(value, '__module__', '') + '.' + getattr(value, '__qualname__', str(value))
    return str(value)


def configure(spec):
    repo = Path(spec['repo_path']).resolve()
    if Path.cwd().resolve() != repo: raise ValueError('训练进程工作目录不匹配')
    if source_revision(repo) != spec['source_revision']: raise ValueError('排队期间源码已变化，请重新查看参数后提交训练')
    import mjlab.tasks
    import mjlab_microduck
    from mjlab.scripts.train import TrainConfig
    package = Path(mjlab_microduck.__file__).resolve().parent
    if package != (repo/'src/mjlab_microduck').resolve(): raise ValueError('任务插件来源不是所选工作区')
    digest = hashlib.sha256()
    for file in sorted((package/'tasks').glob('*.py')): digest.update(file.read_bytes())
    if spec['base_config_revision'] != digest.hexdigest()[:20]+':'+spec['task_id']: raise ValueError('任务注册配置版本已变化')
    cfg = TrainConfig.from_task(spec['task_id'])
    definitions = {f['path']: f for f in spec['field_definitions']}
    for name, term in cfg.env.rewards.items():
        if term is None: continue
        definitions['env.rewards.'+name+'.weight'] = {'type':'number'}
        for key, value in term.params.items():
            if isinstance(value, (int,float)) and not isinstance(value, bool): definitions['env.rewards.'+name+'.params.'+key] = {'type':'number'}
    for path, value in spec['overrides'].items():
        field = definitions.get(path)
        if not field: raise ValueError('未经支持的训练参数：'+path)
        kind = field['type']
        if kind in ('number','integer'):
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value): raise ValueError('参数不是有限数值：'+path)
            if kind=='integer' and type(value)!=int: raise ValueError('参数必须为整数：'+path)
            if field.get('minimum') is not None and value<field['minimum']: raise ValueError('参数低于允许范围：'+path)
            if field.get('maximum') is not None and value>field['maximum']: raise ValueError('参数超出允许范围：'+path)
        elif kind=='string' and not isinstance(value,str): raise ValueError('名称必须为字符串')
        parts=path.split('.');target={'env':cfg.env,'agent':cfg.agent}[parts[0]]
        for key in parts[1:-1]: target=target[key] if isinstance(target,dict) else getattr(target,key)
        if isinstance(target,dict): target[parts[-1]]=value
        else: setattr(target,parts[-1],value)
    cfg.agent.resume=False
    cfg.agent.logger='tensorboard'
    cfg.env.seed=cfg.agent.seed
    from workers.velocity_metrics import MINIMUM_TARGET, MINIMUM_PLANAR_TARGET
    effective={'agent':plain(cfg.agent),'env':plain(cfg.env),'training':{'gpu_index':spec['gpu_index'],'gpu_uuid':spec['gpu_uuid'],'logical_device':'cuda:0','mode':'fresh','job_id':spec['job_id'],'notes':spec['notes'],
        'velocity_tracking':{'relative_definition':'abs(actual-target)/abs(target)', 'relative_min_target':list(MINIMUM_TARGET), 'relative_min_planar_target':MINIMUM_PLANAR_TARGET,
                             'aggregation':'per-rollout mean over finite control-step samples; relative values use eligible targets only; auto-reset steps excluded', 'axes':['x','y','yaw'], 'coordinate_frame':'body'}}}
    return cfg,effective


class Progress:
    def __init__(self, request, spec):
        self.path=request.parent/'progress.json';self.spec=spec;self.times=deque(maxlen=31);self.samples=deque(maxlen=31);self.data={'status':'starting','started_at':time.time(),'progress':{},'message':'加载所选任务配置'};self.run=None
    def write(self, **changes):
        self.data.update(changes);atomic(self.path,self.data)
    def frame(self, **kw):
        now=time.monotonic();self.times.append(now)
        observed=time.time();collect=kw['collect_time'];learn=kw['learn_time']
        self.samples.append({'step':kw['it'],'wall_time':observed,'seconds':collect+learn,'collection_seconds':collect,'learning_seconds':learn})
        done=kw['it']-kw['start_it']+1;planned=kw['total_it']-kw['start_it'];eta=None
        if len(self.times)>=4:
            seconds=(self.times[-1]-self.times[0])/(len(self.times)-1);eta=max(0,planned-done)*seconds
        self.write(status='running',message='原生训练运行中',progress={'raw_index':kw['it'],'start_index':kw['start_it'],'completed_this_run':done,'planned_this_run':planned,'eta_seconds':eta,'estimated_end_at':observed+eta if eta is not None else None,'observed_at':observed,'learning_rate':kw['learning_rate'],'timing':summarize_timing(self.samples,now=observed)})


def main():
    parser=argparse.ArgumentParser();parser.add_argument('request',type=Path);parser.add_argument('--prepare-only',action='store_true');parser.add_argument('--output-dir',type=Path)
    args=parser.parse_args();spec=json.loads(args.request.read_text())
    if args.prepare_only:
        os.environ['CUDA_VISIBLE_DEVICES']=''
        cfg,effective=configure(spec)
        output=args.output_dir or args.request.parent
        output.mkdir(parents=True,exist_ok=True);atomic(output/'prepared.json',effective)
        print(json.dumps({'prepared':True,'environment_created':False,'task_id':spec['task_id'],'num_envs':cfg.env.scene.num_envs,'iterations':cfg.agent.max_iterations,'output':str(output/'prepared.json')}));return
    if os.environ.get('CUDA_VISIBLE_DEVICES')!=spec['gpu_uuid']: raise ValueError('GPU 映射与用户明确选择的设备不匹配')
    def stop_signal(_signum,_frame):raise KeyboardInterrupt('用户停止训练')
    signal.signal(signal.SIGTERM,stop_signal)
    progress=Progress(args.request,spec);progress.write()
    run_dir=None;record=None
    try:
        cfg,effective=configure(spec)
        repo=Path(spec['repo_path']).resolve();base=Path(spec['log_base']).resolve()
        if base!=repo/'logs/rsl_rl/web' or repo not in base.parents: raise ValueError('训练日志必须位于自己的工作区')
        run_dir=base/(time.strftime('%Y-%m-%d_%H-%M-%S')+'_'+spec['job_id'])
        run_dir.mkdir(parents=True,exist_ok=False)
        record=begin_run(run_dir,task_id=spec['task_id'],policy_name=cfg.agent.run_name,experiment_name=cfg.agent.experiment_name,algorithm=cfg.agent.algorithm.class_name,effective_config=effective,planned_iterations=cfg.agent.max_iterations,task_config_revision=spec['base_config_revision'],source={'kind':'web','job_id':spec['job_id'],'repo_path':str(repo),'pid':os.getpid(),'gpu_index':spec['gpu_index'],'gpu_uuid':spec['gpu_uuid']})
        try:
            start_tensorboard(repo,run_dir,record['run_id'])
        except Exception as error:
            print(f'TensorBoard 自动启动失败；训练继续：{error}',flush=True)
        progress.write(run_path=str(run_dir),run_id=record['run_id'],message='初始化原生训练环境',progress={'raw_index':None,'start_index':0,'completed_this_run':0,'planned_this_run':cfg.agent.max_iterations,'eta_seconds':None,'estimated_end_at':None})
        import mjlab.scripts.train as native
        original=native.load_runner_cls(spec['task_id']) or native.MjlabOnPolicyRunner
        class ObservedRunner(original):
            def __init__(self,*pos,**kw):
                super().__init__(*pos,**kw)
                from workers.training.velocity_metrics import RolloutVelocityMetrics
                velocity_metrics=RolloutVelocityMetrics(self.env.unwrapped)
                original_log=self.logger.log
                def log(*pos,**kw):
                    original_log(*pos,**kw)
                    progress.frame(**kw)
                    writer=self.logger.writer
                    if writer is not None:
                        velocity_metrics.write(writer,kw['it'])
                        # Native curriculum can mutate these actual runtime weights.
                        reward_manager=self.env.unwrapped.reward_manager
                        for name in reward_manager.active_terms:
                            term=reward_manager.get_term_cfg(name)
                            writer.add_scalar('RewardWeight/'+name,float(term.weight),kw['it'])
                        writer.flush()
                self.logger.log=log
                mark_state(run_dir,record['run_id'],'running');progress.write(status='running',message='训练环境已初始化')
        native.load_runner_cls=lambda task_id:ObservedRunner
        native.run_train(spec['task_id'],cfg,run_dir)
        mark_state(run_dir,record['run_id'],'completed');progress.write(status='completed',ended_at=time.time(),message='训练已完成，权重与 TensorBoard 日志已保存')
    except KeyboardInterrupt:
        if record: mark_state(run_dir,record['run_id'],'stopped')
        progress.write(status='stopped',ended_at=time.time(),message='用户停止训练');print('用户停止训练',flush=True)
    except Exception as exc:
        if record: mark_state(run_dir,record['run_id'],'failed')
        progress.write(status='failed',ended_at=time.time(),message=str(exc)[:500]);traceback.print_exc();raise

if __name__=='__main__':main()
