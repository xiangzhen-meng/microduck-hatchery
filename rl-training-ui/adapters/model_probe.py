"""CPU-only model compile/inspection. Does not create an environment or renderer."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from adapters.model_tools import describe, entity_model
import mujoco
p=argparse.ArgumentParser()
p.add_argument('--task');p.add_argument('--xml');p.add_argument('--output',required=True)
a=p.parse_args()
if a.task:
    import mjlab.tasks
    import mjlab_microduck
    from mjlab.tasks.registry import load_env_cfg
    package=Path(mjlab_microduck.__file__).resolve().parent
    if package != (Path.cwd()/'src/mjlab_microduck').resolve(): raise ValueError('工作区源码路径不匹配')
    cfg=load_env_cfg(a.task,play=True)
    name,entity,model=entity_model(cfg,a.xml)
    result=describe(model,cfg,entity)
    result['entity_name']=name
    result['spec_factory']=getattr(cfg.scene.entities[name].spec_fn,'__qualname__','imported MJCF')
else:
    model=mujoco.MjSpec.from_file(a.xml).compile()
    result=describe(model)
output=Path(a.output).resolve()
output.mkdir(parents=True,exist_ok=True)
mujoco.mj_saveModel(model,str(output/'model.mjb'))
result['model_sha256']=hashlib.sha256((output/'model.mjb').read_bytes()).hexdigest()
result['compiled_path']=str(output/'model.mjb')
print('__RL_UI_JSON__'+json.dumps(result,ensure_ascii=False,allow_nan=False))
