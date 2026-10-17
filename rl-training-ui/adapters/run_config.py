"""Read saved configuration as data, never instantiate YAML Python objects."""
import hashlib,json,math
from pathlib import Path


def flatten(value,prefix='',out=None):
    out={} if out is None else out
    if isinstance(value,dict):
        for key,item in value.items():flatten(item,prefix+'.'+str(key) if prefix else str(key),out)
    elif value is None or isinstance(value,(str,bool,int,float,list)):
        if not isinstance(value,float) or math.isfinite(value):out[prefix]=value
    return out


def yaml_data(path):
    import yaml
    if path.stat().st_size>4*1024*1024:raise ValueError('配置超过 4 MiB')
    node=yaml.compose(path.read_text(),Loader=yaml.SafeLoader)
    visiting=set();count=0
    def read(n,depth=0):
        nonlocal count
        count+=1
        if depth>30 or count>60000 or id(n) in visiting:raise ValueError('配置嵌套或节点数过多')
        visiting.add(id(n))
        try:
            if isinstance(n,yaml.MappingNode):return {str(read(k,depth+1)):read(v,depth+1) for k,v in n.value}
            if isinstance(n,yaml.SequenceNode):return [read(v,depth+1) for v in n.value]
            if n.tag=='tag:yaml.org,2002:null':return None
            if n.tag=='tag:yaml.org,2002:bool':return n.value.lower() in ('true','yes','on')
            if n.tag in ('tag:yaml.org,2002:int','tag:yaml.org,2002:float'):
                return yaml.safe_load(n.value)
            return n.value
        finally:visiting.remove(id(n))
    return read(node) if node else {}


def read_config(directory,manifest):
    directory=Path(directory).resolve();values={};sources={};warnings=[]
    for name in ('agent','env'):
        path=directory/'params'/f'{name}.yaml'
        if not path.is_file():continue
        try:
            found=flatten(yaml_data(path),name)
            values.update(found);sources.update({k:f'params/{name}.yaml' for k in found})
        except Exception as exc:warnings.append(f'{name} 配置无法读取：{str(exc)[:160]}')
    metadata=manifest.get('config',{}) if isinstance(manifest,dict) else {}
    metadata=metadata if isinstance(metadata,dict) else {}
    relative=metadata.get('effective_path','params/effective_config.json')
    if isinstance(relative,str):
        path=(directory/relative).resolve()
        if directory in path.parents and path.is_file():
            try:
                raw=path.read_bytes()
                if len(raw)>4*1024*1024:raise ValueError('快照超过 4 MiB')
                expected=metadata.get('effective_sha256')
                if expected and hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('快照 SHA256 与 manifest 不一致')
                value=json.loads(raw)
                if not isinstance(value,dict):raise ValueError('快照必须为对象')
                found=flatten(value)
                values.update(found);sources.update({k:relative for k in found})
            except Exception as exc:warnings.append('有效配置快照无法读取：'+str(exc)[:160])
    weights={key[len('env.rewards.'):-len('.weight')]:value for key,value in values.items() if key.startswith('env.rewards.') and key.endswith('.weight') and isinstance(value,(int,float)) and not isinstance(value,bool)}
    return values,sources,weights,warnings
