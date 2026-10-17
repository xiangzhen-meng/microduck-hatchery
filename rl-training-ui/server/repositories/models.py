"""Freeze MJCF and referenced assets in UI state; never alter source models."""
import hashlib
import os
import shutil
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from server.domain import ApiError

class ModelRepository:
    def __init__(self,state):
        self.state=state
        self.directory=state.directory/'models'

    def entries(self,wid):
        return self.state.read('models',{}).get(wid,[])

    def import_files(self,wid,body):
        raw=body.get('xml_path','');root_raw=body.get('asset_root','')
        if not isinstance(raw,str) or not Path(raw).is_absolute():
            raise ApiError(422,'model_path','请输入服务器上 MJCF/XML 的绝对路径')
        source=Path(raw).resolve()
        base=Path(root_raw).resolve() if root_raw else source.parent
        if not source.is_file() or source.suffix.lower()!='.xml' or not base.is_dir() or base not in source.parents:
            raise ApiError(422,'model_path','XML 必须位于指定资源根目录内')
        name=body.get('name') or source.stem
        if not isinstance(name,str) or len(name)>100: raise ApiError(422,'model_name','模型名称最多 100 个字符')
        # Validate references before a compiler can read anything outside the selected bundle.
        visited=set();assets=set();size=0
        def read_xml(path):
            nonlocal size
            path=path.resolve()
            if path in visited:return
            if base not in path.parents: raise ApiError(422,'asset_path','模型资源引用超出资源根目录')
            visited.add(path);assets.add(path)
            raw_xml=path.read_bytes()
            if len(raw_xml)>8*1024**2 or b'<!DOCTYPE' in raw_xml or b'<!ENTITY' in raw_xml:
                raise ApiError(422,'model_xml','XML 过大或包含不支持的实体声明')
            try: tree=ET.fromstring(raw_xml)
            except ET.ParseError as exc:raise ApiError(422,'model_xml','XML 无法解析：'+str(exc))
            if tree.find('.//plugin') is not None:raise ApiError(422,'model_plugin','首版模型导入不支持原生插件')
            compiler=tree.find('compiler')
            def directory(key):return compiler.get(key,'') if compiler is not None else ''
            for node in tree.iter():
                file=node.get('file')
                if not file:continue
                prefix=directory('meshdir') if node.tag=='mesh' else directory('texturedir') if node.tag=='texture' else ''
                target=(path.parent/prefix/file).resolve()
                if base not in target.parents or not target.is_file():raise ApiError(422,'asset_missing','资源缺失或位于根目录之外：'+file)
                assets.add(target)
                if target.suffix.lower()=='.xml':read_xml(target)
        read_xml(source)
        for path in assets:
            size+=path.stat().st_size
        if len(assets)>4096 or size>256*1024**2:raise ApiError(422,'model_limit','模型资源最多 4096 文件、256 MiB')
        mid='model-'+uuid.uuid4().hex[:16]
        dest=self.directory/wid/mid/'assets'
        digest=hashlib.sha256()
        for path in sorted(assets):
            relative=path.relative_to(base);target=dest/relative
            target.parent.mkdir(parents=True,exist_ok=True)
            data=path.read_bytes()
            digest.update(relative.as_posix().encode());digest.update(data)
            target.write_bytes(data)
        entry={'model_id':mid,'name':name,'source':'imported','task_id':body.get('task_id') or None,
               'original_xml':str(source),'xml_path':str(dest/source.relative_to(base)),
               'asset_sha256':digest.hexdigest(),'asset_count':len(assets),'size_bytes':size}
        with self.state.lock:
            entries=self.state.read('models',{});entries.setdefault(wid,[]).append(entry);self.state.write('models',entries)
        return entry
