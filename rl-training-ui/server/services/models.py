"""Model catalog and independent CPU model inspection, never HTTP-side MuJoCo."""
import hashlib
import threading
from adapters.runtime import probe,close_workers
from adapters.model_revision import model_revision
from server.domain import ApiError
from server.repositories.models import ModelRepository

class ModelService:
    def __init__(self,workspaces,catalog):
        self.workspaces,self.catalog=workspaces,catalog
        self.repository=ModelRepository(workspaces.repository)
        self.lock=threading.RLock();self.locks={};self.identities={}

    @staticmethod
    def native_id(tid):return 'native-'+hashlib.sha256(tid.encode()).hexdigest()[:20]

    def list(self,wid):
        w=self.workspaces.get(wid)
        if w['source']=='fixture':return []
        # Model identity comes from the registered task, not a robot-name substring.
        # The CPU detail probe resolves its articulation from the actual task config.
        native=[{'model_id':self.native_id(t['task_id']),'name':'任务原生机体','task_id':t['task_id'],'source':'registered'} for t in self.catalog.list(wid)['tasks']]
        return native+self.repository.entries(wid)

    def get(self,wid,mid):
        item=next((m for m in self.list(wid) if m['model_id']==mid),None)
        if not item:raise ApiError(404,'model_missing','这个工作区内没有所选模型')
        return dict(item)

    def details(self,wid,mid):
        item=self.get(wid,mid);w=self.workspaces.get(wid)
        identity=model_revision(w['repo_path'])
        directory=self.repository.directory/wid/mid
        cachefile=directory/'detail.json'
        with self.lock: lock=self.locks.setdefault((wid,mid),threading.RLock())
        with lock:
            previous=self.identities.get(wid)
            if previous is not None and previous!=identity:close_workers(w['repo_path'],'model_probe.py')
            self.identities[wid]=identity
            import json
            if cachefile.is_file():
                cached=json.loads(cachefile.read_text())
                if cached.get('source_revision')==identity:return cached
            args=['--output',str(directory)]
            if item.get('task_id'):args+=['--task',item['task_id']]
            if item.get('xml_path'):args+=['--xml',item['xml_path']]
            data=probe(w,'model_probe.py',args)
            result={**item, **data, "parameter_source": data["source"], "source": item["source"], "source_revision": identity}
            directory.mkdir(parents=True,exist_ok=True)
            pending=cachefile.with_suffix('.pending');pending.write_text(json.dumps(result,ensure_ascii=False,allow_nan=False));pending.replace(cachefile)
            return result

    def import_model(self,wid,body):
        w=self.workspaces.get(wid)
        if w['source']=='fixture':raise ApiError(422,'fixture_readonly','请先选择个人工作区')
        tid=body.get('task_id')
        if tid and tid not in [x['task_id'] for x in self.catalog.list(wid)['tasks']]:raise ApiError(422,'task_missing','测试任务未注册')
        entry=self.repository.import_files(wid,body)
        # Import persists even if compatibility inspection needs correction. Expose its state.
        try:return dict(self.details(wid,entry['model_id']),inspection_status='ready')
        except ApiError as exc:return dict(entry,inspection_status='unavailable',inspection_error=exc.message)

    def selection(self,wid,mid,tid):
        model=self.get(wid,mid)
        if model.get('task_id')!=tid:raise ApiError(422,'model_task_mismatch','模型必须绑定到当前测试任务；请选对应原生模型或导入时绑定任务')
        details=self.details(wid,mid)
        return {k:details[k] for k in ('model_id','name','source','task_id','compiled_path','model_sha256','source_revision','interface_sha256','entity_name') if k in details}|({'xml_path':model['xml_path']} if model.get('xml_path') else {})
