"""Read-only discovery of this account's training processes in registered workspaces."""
import csv,io,json,os,subprocess,time
from datetime import datetime
from pathlib import Path


def process_identity(pid):
    try:
        p=Path('/proc')/str(pid);raw=(p/'stat').read_text();parts=raw[raw.rfind(')')+2:].split()
        if parts[0]=='Z':return None
        if p.stat().st_uid!=os.getuid():return None
        return {'pid':int(pid),'start_ticks':int(parts[19]),'args':(p/'cmdline').read_bytes().rstrip(b'\0').decode(errors='replace').split('\0'),'cwd':os.readlink(p/'cwd')}
    except (OSError,ValueError):return None


def gpu_inventory():
    try:
        result=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,name,memory.used,memory.total,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=4,check=True)
        return {'devices':[{'index':int(r[0]),'uuid':r[1].strip(),'name':r[2].strip(),'memory_used_mb':int(r[3]),'memory_total_mb':int(r[4]),'utilization_percent':int(r[5])} for r in csv.reader(io.StringIO(result.stdout))],'notice':''}
    except (OSError,subprocess.SubprocessError,ValueError):return {'devices':[],'notice':'无法读取 GPU 设备，请检查现有驱动服务；未修改环境。'}


def training_processes(workspaces):
    repos={str(Path(w['repo_path']).resolve()):w['workspace_id'] for w in workspaces if w.get('repo_path')}
    boot=int(next(line.split()[1] for line in Path('/proc/stat').read_text().splitlines() if line.startswith('btime ')));hz=os.sysconf('SC_CLK_TCK');result=[]
    for path in Path('/proc').iterdir():
        if not path.name.isdigit():continue
        item=process_identity(int(path.name))
        if not item or item['cwd'] not in repos:continue
        args=item['args'];tokens=[Path(a).name.lower() for a in args[:4]]
        if not any(t=='train' or t=='train.py' or t.endswith('_train.py') or (t.startswith('train_') and t.endswith('.py')) or a=='mjlab.scripts.train' for t,a in zip(tokens,args[:4])):continue
        # An eval/web controller is never inferred to be training.
        if any('web_control' in a or '/workers/evaluation/' in a for a in args):continue
        task=next((a for a in args if a.startswith('Mjlab-')),None)
        flags={args[i]:args[i+1] for i in range(len(args)-1) if args[i].startswith('--')}
        result.append(dict(item,workspace_id=repos[item['cwd']],task_id=task,policy_name=flags.get('--agent.run-name') or flags.get('--agent.run_name'),device=flags.get('--device') or flags.get('--gpu-ids'),started_at=boot+item['start_ticks']/hz,log_path=flags.get('--log-dir')))
    for process in result:
        repo=Path(process['cwd'])
        # Explicit launch metadata, never infer a record from policy name or chronology.
        for path in sorted((repo/'run_logs').glob('*.json'),reverse=True)[:128]:
            try:
                if path.stat().st_size>1024*1024:continue
                data=json.loads(path.read_text())
                started=datetime.fromisoformat(data['started_at']).timestamp()
                if data.get('pid')!=process['pid'] or abs(started-process['started_at'])>5:continue
                if Path(data.get('workspace','')).resolve()!=repo:continue
                run=Path(data.get('run_directory','')).resolve()
                if repo not in run.parents or not run.is_dir():continue
                if process['task_id'] and data.get('task_id')!=process['task_id']:continue
                process.update(log_path=str(run),record_id=data.get('run_id'),metadata_source=str(path),device=data.get('physical_gpu_index',process['device']))
                break
            except (OSError,ValueError,KeyError,TypeError):continue
    return result
