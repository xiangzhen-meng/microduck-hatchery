# 训练日志与记录规范 v1

任务选择器显示 `任务名称 · N 次记录`。N 是当前工作区中有效、去重并归属于该注册任务 ID 的运行记录数。一次训练、一次续训各算一条独立运行；checkpoint、TensorBoard event 文件和 Web 配置草稿不增加次数。移除 Web 登记的记录不计数，恢复登记后重新计入。未保存任务 ID 的旧记录单列为“未归类”，不根据目录名把它算入某个任务。

## 推荐目录

```text
<个人工作区>/logs/rsl_rl/<experiment_name>/<UTC时间>_<policy_name>/
  manifest.json                    # 身份、任务、策略、状态、计数起点
  params/agent.yaml                # 保留原训练框架参数
  params/env.yaml                  # 保留原训练框架环境参数
  params/effective_config.json     # 本次完整有效配置快照，运行期间不改
  events.out.tfevents.*            # TensorBoard 原始事件
  model_<iteration>.pt             # checkpoint
  rollouts/                       # 后续可选的 3D 回放
```

默认自动发现个人源码目录中的 `logs/` 与 `runs/`。可关闭自动发现，也可添加已有的外部日志根目录；不会扫描整个 home 或跟随根目录之外的子目录符号链接。默认上限为 200 条记录、3000 个目录、4 层深度、每目录 2048 个条目；超过上限显示提示，可缩小根目录或手动登记具体运行目录。后端扫描缓存 10 秒，Web 可见时每 15 秒更新列表；“重新扫描”绕过缓存。

## manifest

正式契约为 `contracts/schemas/run-manifest.schema.json`。

- `schema_version=1`，`run_id` 是启动时生成的 UUID，不用策略名称充当运行身份。
- `task_id` 必须直接保存注册表中实际选择的完整 ID；`policy_name` 是这次策略/实验的名称；`experiment_name` 是日志分组名称。这三个概念分别保存。
- `algorithm`、`started_at`、`run_state` 显式保存。结束、停止、失败由训练启动器更新状态；日志停止写入不能证明训练已结束。
- `iteration.counter_kind=zero_based_absolute`，`start_index` 是本次第一次记录的绝对 iteration，`planned_this_run` 是本次预算。只有训练框架确认该计数约定时才填写；旧日志不反推起点。
- `config.effective_sha256` 绑定完整配置快照；`task_config_revision` 可记录注册默认配置版本。完整快照由最终参数合并之后的有效配置生成。
- `source` 可保存个人仓库路径及 Git commit。`resume` 可保存父运行 ID 与输入 checkpoint；每次续训创建新的运行目录，记录之间通过父 ID 关联。
- 模型版本、轨迹 manifest 和资产 hash 由后续 3D 契约补充，不能把旧的 15 关节参考外形视为任意任务的真实模型。

## 可接入的写入钩子

`integration/run_manifest.py` 仅用标准库，提供 `begin_run(...)` 和 `mark_state(...)`。由用户自己的训练启动器显式调用：在创建日志目录并完成参数合并后写入 manifest 和配置快照，在进入训练与退出时更新生命周期。Web 服务不导入或调用这个模块。

```python
from integration.run_manifest import begin_run, mark_state

record = begin_run(
    run_dir, task_id=registered_task_id, policy_name=run_name,
    experiment_name=experiment_name, algorithm="PPO",
    effective_config=serialized_final_config,
    start_index=first_logged_absolute_iteration,
    planned_iterations=this_run_budget,
)
mark_state(run_dir, record["run_id"], "running")
# 训练启动器在结束、异常、用户停止时分别标记 completed、failed、stopped。
```

该钩子不启动训练，不覆盖已有 manifest 或配置快照。本轮仅用自有 `/tmp` 样例目录验证，还未改动或接入任何现有训练入口；因此新训练自动遵守规范，需要下一步把钩子接入用户指定的个人启动器。

## 旧记录与 Web 增删

扫描 TensorBoard 事件、`params/agent.yaml`、`model_*.pt` 或含任务 ID 的 manifest 即识别为运行目录。安全读取 agent 文件的顶层名称只用于显示，不执行 YAML 对象构造。原始 `manifest.task_id` 优先；没有它时，可通过“编辑归属”在 UI 状态目录补充 task ID。来源明确显示“原始 manifest / Web 补充登记 / 未归类”。

Web 导入目录只读取已有文件；移除记录仅保存移除状态，保留日志、checkpoint 和训练进程，自动扫描不会把它重新加入。恢复登记可撤回移除。规范记录的 `manifest.run_id` 直接作为 Web 运行 ID，同一 UUID 的多个目录副本只计一次；副本任务归属冲突时显示警告并保留未归类。旧记录没有规范 UUID 时，按规范化绝对路径生成 ID，移动旧目录后需要重新登记。跨目录父子关系使用原始 UUID。

移除工作区只移除登记，重新登记同一源码路径可以找回 UI 草稿。删除配置草稿只删除 UI 自有元数据，不删除任何训练文件。
