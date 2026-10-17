"""Composition root. Heavy training runs only in explicit isolated workers."""
import argparse, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server.repositories.state import StateRepository
from server.services.workspaces import WorkspaceService
from server.services.catalog import CatalogService
from server.services.runs import RunService
from server.services.evaluation_history import EvaluationHistoryService
from server.services.tensorboard import TensorboardService
from server.services.events import EventService
from server.services.drafts import DraftService
from server.services.models import ModelService
from server.services.checkpoints import CheckpointService
from server.services.evaluation_profiles import EvaluationProfileService
from server.services.visualizations import VisualizationService
from server.processes.evaluation_manager import EvaluationManager
from server.services.training import TrainingService
from server.processes.training_manager import TrainingManager
from server.routing import StudioServer
from adapters.runtime import close_workers

def make_services(mode, state_dir, evaluation_device="cuda:0", training_enabled=False):
    repository = StateRepository(state_dir)
    workspaces = WorkspaceService(repository, mode)
    workspaces.training_enabled = training_enabled
    catalog = CatalogService(workspaces)
    runs = RunService(workspaces, catalog)
    checkpoints = CheckpointService(runs)
    profiles = EvaluationProfileService(catalog)
    manager = EvaluationManager(state_dir, evaluation_device)
    models = ModelService(workspaces, catalog)
    visualization = VisualizationService(workspaces, runs, checkpoints, profiles, manager, models)
    drafts = DraftService(repository, catalog)
    training_manager = TrainingManager(repository, training_enabled)
    training = TrainingService(workspaces, catalog, runs, drafts, training_manager)
    return {'evaluation_history': EvaluationHistoryService(runs), 'tensorboard': TensorboardService(workspaces, runs), 'training': training, 'training_manager': training_manager, 'models': models, 'checkpoints': checkpoints, 'evaluation_profiles': profiles, 'evaluation_manager': manager, 'visualizations': visualization, 'mode': mode, 'workspaces': workspaces, 'catalog': catalog, 'runs': runs, 'events': EventService(runs), 'drafts': drafts}

def main():
    p = argparse.ArgumentParser(description='MicroDuck RL 决策台（本机训练决策台）')
    p.add_argument('--mode', choices=['fixture', 'readonly'], default='fixture')
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=5180)
    p.add_argument('--state-dir', default=str(ROOT / 'state'))
    p.add_argument('--evaluation-device', default='cuda:0', help='显式策略测试设备；不会自动选择 GPU')
    p.add_argument('--enable-training', action='store_true', help='允许用户点击按钮后提交独立训练任务；不会在打开页面时训练')
    a = p.parse_args()
    if a.host not in ('127.0.0.1', 'localhost', '::1'):
        p.error('当前版本仅监听本机回环地址，请通过端口转发访问')
    server = StudioServer((a.host, a.port), make_services(a.mode, a.state_dir, a.evaluation_device, a.enable_training), ROOT / 'web')
    if a.enable_training:
        server.services['training_manager'].start()
    print(f'MicroDuck RL 已启动 http://{a.host}:{server.server_port} / mode={a.mode} / state={a.state_dir}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        server.services['training_manager'].close()
        server.services['evaluation_manager'].close()
        close_workers()
if __name__ == '__main__':
    main()
