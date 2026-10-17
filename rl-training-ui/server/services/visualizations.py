"""Evaluation application service: selection, contracts and bounded controls."""
import math
from contracts.disturbance_controls import validate_disturbance
from contracts.task_resets import validate_task_reset
from adapters.source_revision import source_revision
from server.domain import ApiError

class VisualizationService:
    def __init__(self, workspaces, runs, checkpoints, profiles, manager, models):
        self.models = models
        self.workspaces, self.runs, self.checkpoints, self.profiles, self.manager = workspaces, runs, checkpoints, profiles, manager

    def prepare(self, wid, body):
        workspace = self.workspaces.get(wid)
        if workspace['source'] == 'fixture':
            raise ApiError(422, 'real_workspace_required', '请选择有真实模型的个人工作区')
        rid, tid = body.get('run_id'), body.get('task_id')
        run = self.runs.get(wid, rid)
        if run['task_id'] and run['task_id'] != tid:
            raise ApiError(422, 'task_mismatch', '已归属任务的记录必须使用其对应测试任务')
        profile = self.profiles.get(wid, tid, body.get('profile_id', 'registered-play-v1'))
        source, checkpoint = self.checkpoints.resolve(wid, rid, body.get('checkpoint_id'))
        seed, seconds = body.get('seed', 42), body.get('sim_seconds', profile['default_sim_seconds'])
        if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2**31 - 1:
            raise ApiError(422, 'invalid_seed', 'seed 需要为 0 到 2147483647 的整数')
        if seconds is not None and (isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not math.isfinite(seconds) or seconds < 1):
            raise ApiError(422, 'invalid_duration', '定时观察时长需要至少 1 仿真秒；持续观察不设置时长')
        model = self.models.selection(wid, body.get('model_id'), tid)
        spec = {'model': model, 'kind': 'policy', 'workspace_id': wid, 'repo_path': workspace['repo_path'], 'run_id': rid, 'run_path': run['run_path'],
                'task_id': tid, 'task_binding': 'record' if run['task_id'] else 'explicit_test_only',
                'checkpoint': checkpoint, 'profile': profile, 'seed': seed, 'sim_seconds': seconds,
                'source_revision': source_revision(workspace['repo_path'])}
        return spec, source, checkpoint

    def preflight(self, wid, body):
        spec, _, _ = self.prepare(wid, body)
        return dict(spec, device=self.manager.device, notice='文件与任务选择已核对；观测、网络和归一化兼容性将在独立 worker 严格加载时验证。')

    def start(self, wid, body):
        spec, source, checkpoint = self.prepare(wid, body)
        return self.manager.create(spec, source, checkpoint)

    def preview_model(self, wid, body):
        workspace = self.workspaces.get(wid)
        model = self.models.details(wid, body.get("model_id"))
        spec = {"kind": "model", "workspace_id": wid, "repo_path": workspace["repo_path"], "model": model,
                "profile": {"max_wall_seconds": 600, "width": 960, "height": 540, "display_fps": 10}}
        return self.manager.create(spec, None, None)

    def control(self, wid, sid, body):
        action = body.get('action')
        if self.manager.get(wid, sid).get('kind') == 'model' and action != 'camera':
            raise ApiError(422, 'model_view_control', '模型查看仅支持相机操作')
        if action not in ('pause', 'resume', 'step', 'reset', 'camera','task_command','disturbance','task_reset'):
            raise ApiError(422, 'unknown_control', '控制指令不存在')
        if action == 'camera':
            if body.get('mode') not in ('orbit', 'pan', 'zoom', 'reset', 'follow'):
                raise ApiError(422, 'camera_mode', '相机操作不存在')
            for key in ('dx', 'dy'):
                value = body.get(key, 0)
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or abs(value) > 500:
                    raise ApiError(422, 'camera_value', '相机输入超出范围')
        if action=='task_command':
            entries=self.manager.get(wid,sid).get('protocol',{}).get('commands',[])
            entry=next((x for x in entries if x['name']==body.get('name') and x['supported']),None)
            if not entry:raise ApiError(422,'command_unsupported','当前任务不支持所选手动命令')
            if body.get('mode','hold') not in ('hold','release'):raise ApiError(422,'command_mode','命令模式无效')
            if body.get('mode','hold')=='hold':
                values=body.get('values')
                if not isinstance(values,list) or len(values)!=len(entry['fields']):raise ApiError(422,'command_dimensions','命令维度不匹配')
                for value,field in zip(values,entry['fields']):
                    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not field['range'][0]<=value<=field['range'][1]:raise ApiError(422,'command_range','命令超出注册任务范围')
                    if field.get('choices') and value not in [c['value'] for c in field['choices']]:raise ApiError(422,'command_choice','命令选项无效')
        if action=='disturbance':
            try:validate_disturbance(body,self.manager.get(wid,sid).get('protocol',{}).get('disturbances',[]))
            except ValueError as exc:raise ApiError(422,'disturbance_control',str(exc)) from exc
        if action=='task_reset':
            try:validate_task_reset(body,self.manager.get(wid,sid).get('protocol',{}).get('task_resets'))
            except ValueError as exc:raise ApiError(422,'task_reset',str(exc)) from exc
        return self.manager.command(wid, sid, body)
