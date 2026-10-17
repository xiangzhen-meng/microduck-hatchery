"""Positive CPU validation using isolated fake workers; never launches mjlab."""
import json, os, signal, sys, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
from server.app import make_services
from server.processes.training_manager import TrainingManager
from server.repositories.state import StateRepository
from integration.run_manifest import begin_run
from adapters.process_inventory import training_processes
from datetime import datetime,timezone
from test_studio import check_schema

FAKE = '''import json,os,sys,time,signal
from pathlib import Path
r=Path(sys.argv[1]);s=json.loads(r.read_text());p=r.parent/'progress.json'
def write(status):
 t=p.with_suffix('.pending');t.write_text(json.dumps({'status':status,'progress':{'completed_this_run':3,'planned_this_run':10},'message':'CPU fixture'}));os.replace(t,p)
def stop(*a):write('stopped');sys.exit(0)
signal.signal(signal.SIGINT,stop);write('running')
while True:time.sleep(.05)
'''

class TrainingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='rl-ui-training-');self.root=Path(self.tmp.name)
        self.repo=self.root/'source';(self.repo/'src/mjlab_microduck').mkdir(parents=True)
        self.worker=self.root/'fixture_worker.py';self.worker.write_text(FAKE)
        self.s=make_services('fixture',self.root/'state',training_enabled=True)
        self.w=self.s['workspaces'].add({'repo_path':str(self.repo)});self.wid=self.w['workspace_id']
        self.manager=self.s['training_manager']
        self.manager.worker_command=lambda job,request:[sys.executable,'-u',str(self.worker),str(request)]
    def tearDown(self):
        for job in self.manager.refresh():
            if job['status'] not in ('completed','stopped','failed','cancelled'):self.manager.stop(job['job_id'])
        self.manager.close()
        for child in self.manager.handles.values():
            try:child.wait(timeout=3)
            except Exception:child.kill();child.wait()
        self.tmp.cleanup()
    def wait_for(self,predicate):
        until=time.monotonic()+4
        while time.monotonic()<until:
            value=predicate()
            if value:return value
            time.sleep(.04)
        self.fail('CPU worker did not reach expected state')
    def spec(self):
        return {'workspace_id':self.wid,'repo_path':str(self.repo),'gpu_uuid':'GPU-CPU-FIXTURE','gpu_index':1,'task_id':'Registered-Task','policy_name':'configured-policy','planned_iterations':10,'requested_config':{'env.scene.num_envs':64,'agent.max_iterations':10}}
    def test_fifo_idempotency_stop_and_server_restart(self):
        first=self.manager.enqueue(self.spec(),'request-first-123456');duplicate=self.manager.enqueue(self.spec(),'request-first-123456')
        self.assertEqual(first['job_id'],duplicate['job_id'])
        self.wait_for(lambda: next((j for j in self.manager.refresh() if j['status']=='running'),None))
        second=self.manager.enqueue(self.spec(),'request-second-123456')
        self.assertEqual(next(j for j in self.manager.refresh() if j['job_id']==second['job_id'])['status'],'queued')
        first=self.manager.refresh()[0];self.assertIsNotNone(self.manager.identity(first))
        self.manager.close()
        restarted=TrainingManager(self.s['workspaces'].repository,enabled=True)
        self.assertIsNotNone(restarted.identity(first))
        self.assertEqual(restarted.refresh()[0]['progress']['completed_this_run'],3)
        restarted.stop(first['job_id'])
        self.wait_for(lambda: self.manager.refresh()[0]['status']=='stopped')
        restarted.stop(second['job_id']);self.assertEqual(restarted.refresh()[1]['status'],'cancelled');restarted.close()
        self.assertEqual(len(restarted.refresh()),2)
    def test_validated_parameters_and_native_request_are_frozen(self):
        cfg={'task_id':'Registered-Task','config_revision':'cpu-v1','algorithm':'PPO','fields':[{'path':'agent.run_name','type':'string','default_value':'original'},{'path':'env.scene.num_envs','type':'integer','minimum':1,'default_value':4096},{'path':'agent.max_iterations','type':'integer','minimum':1,'default_value':10000},{'path':'agent.num_steps_per_env','type':'integer','minimum':1,'default_value':24}],'rewards':[{'name':'balance','weight':1,'params':{}}]}
        self.s['catalog'].config=lambda wid,tid:cfg
        data={'task_id':'Registered-Task','base_config_revision':'cpu-v1','overrides':{'agent.run_name':'my-policy','env.scene.num_envs':64,'agent.max_iterations':5,'env.rewards.balance.weight':.25},'gpu_index':1,'notes':'human settings','request_id':'request-native-123456'}
        with patch('server.services.training.gpu_inventory',return_value={'devices':[{'index':1,'uuid':'GPU-CPU-FIXTURE','name':'CPU fixture'}],'notice':''}):
            job=self.s['training'].create(self.wid,data)
            same=self.s['training'].create(self.wid,data)
        check_schema(job,'training-job')
        check_schema(data,'training-request')
        self.assertEqual(job['job_id'],same['job_id']);request=json.loads((self.manager.directory/job['job_id']/'request.json').read_text())
        self.assertEqual(request['num_envs'],64);self.assertEqual(request['planned_iterations'],5);self.assertEqual(request['gpu_index'],1);self.assertEqual(request['overrides']['env.rewards.balance.weight'],.25)
        self.assertEqual(request['mode'],'fresh');self.assertEqual(request['logger'],'tensorboard')
        self.manager.stop(job['job_id'])
    def test_external_training_has_explicit_pid_record_association(self):
        script=self.repo/'train_cpu.py';script.write_text(FAKE)
        self.manager.worker_command=lambda job,request:[sys.executable,'-u',str(script),str(request)]
        job=self.manager.enqueue(self.spec(),'request-external-123456')
        row=self.wait_for(lambda:next((j for j in self.manager.refresh() if j['status']=='running'),None))
        directory=self.repo/'logs/external';directory.mkdir(parents=True)
        launch=self.repo/'run_logs';launch.mkdir()
        (launch/'launch.json').write_text(json.dumps({'pid':row['pid'],'workspace':str(self.repo),'started_at':datetime.now(timezone.utc).isoformat(),'run_directory':str(directory),'run_id':'explicit-run','task_id':None,'physical_gpu_index':1}))
        processes=training_processes([self.w])
        found=next(p for p in processes if p['pid']==row['pid'])
        self.assertEqual(found['record_id'],'explicit-run');self.assertEqual(found['log_path'],str(directory));self.assertEqual(found['device'],1)
        self.manager.stop(row['job_id'])

    def test_saved_configuration_is_data_and_freeze_has_priority(self):
        # The system test interpreter does not have YAML; use the shared CPU parser only.
        directory=self.root/'record';directory.mkdir()
        (directory/'params').mkdir();(directory/'params/agent.yaml').write_text('run_name: saved-policy\nmax_iterations: 777\n')
        (directory/'params/env.yaml').write_text('scene: !!python/object:example.Scene\n  num_envs: 64\nrewards:\n  balance: !!python/object:example.Reward\n    weight: 0.4\n')
        record=begin_run(directory,task_id='Registered-Task',policy_name='saved-policy',experiment_name='test',algorithm='PPO',effective_config={'agent':{'max_iterations':888},'training':{'gpu_index':1}},planned_iterations=888)
        import subprocess
        script='import sys,json;sys.path.insert(0,sys.argv[1]);from adapters.run_config import read_config;from pathlib import Path;d=Path(sys.argv[2]);print(json.dumps(read_config(d,json.loads((d/"manifest.json").read_text()))))'
        root=Path(__file__).resolve().parents[1]
        result=subprocess.run(['/home/renatus/mjlab/.venv/bin/python','-c',script,str(root),str(directory)],capture_output=True,text=True,check=True,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',CUDA_VISIBLE_DEVICES=''))
        values,sources,weights,warnings=json.loads(result.stdout)
        self.assertEqual(values['env.scene.num_envs'],64);self.assertEqual(values['agent.max_iterations'],888);self.assertEqual(sources['agent.max_iterations'],'params/effective_config.json');self.assertEqual(weights['balance'],.4);self.assertEqual(warnings,[])
