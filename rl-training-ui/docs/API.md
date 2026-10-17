# 已实现的 API v1

成功响应：`{schema_version:1,request_id,data}`。错误响应：`{schema_version:1,request_id,error:{code,message,field_errors}}`。

时间为 UTC ISO 8601，前端按用户时区呈现。缺测为 null，保留原始指标 tag。配置路径使用 snake_case。

令 W = `/api/v1/workspaces/{workspace_id}`：

| 方法和路径 | 功能 |
|---|---|
| GET /api/v1/health | 健康、模式和实际训练开关 |
| GET /api/v1/workspaces | 工作区列表 |
| POST /api/v1/workspaces | 注册源码目录、日志根目录与 TensorBoard 地址 |
| PATCH W | 更新名称、日志根目录、自动识别开关或 TensorBoard 地址 |
| DELETE W | 移除工作区登记，文件和草稿保留 |
| GET W/catalog | 任务目录 |
| POST W/refresh | 刷新目录缓存（空对象请求体） |
| GET W/tasks/{task_id}/config | 注册配置与字段元数据 |
| GET / POST W/drafts | 查询草稿 / 保存或更新草稿 |
| DELETE W/drafts/{draft_id} | 删除 UI 配置草稿 |
| GET W/runs | 有效记录；include_removed=true 包含已移除，refresh=true 强制扫描 |
| POST W/runs | 手动登记目录/补充任务归属，保留原始文件 |
| GET W/runs/discovery | 扫描根目录、时间、警告和上限 |
| DELETE W/runs/{run_id} | 移除 Web 登记，不删除文件 |
| POST W/runs/{run_id}/restore | 恢复记录登记 |
| GET W/runs/{run_id} | 记录元数据 |
| GET W/runs/{run_id}/snapshot | 原子摘要与游标 |
| GET W/runs/{run_id}/events?after=cursor | SSE 增量与回放 |
| GET W/runs/{run_id}/tensorboard | 已配置入口与运行标识 |

工作区 POST 请求：`{name,repo_path,logs_roots:[绝对路径],auto_logs:true,tensorboard_url}`。不向所选源码目录写任何状态。

草稿 POST 请求：`{task_id,base_config_revision,overrides:{配置路径:值},notes}`。更新时额外传 `draft_id,draft_revision`。成功返回新的 draft revision；陈旧 revision 返回 409。允许的路径来自字段与奖励标量 schema，禁止任意对象构造。

本次实现的轻量接口以本表为准。[执行计划](PLAN.md) 中更完整的配置预览等仍是后续范围，未实现的接口返回 404。


DELETE 和 restore 请求传空对象 `{}`，执行与其它写入相同的同源校验。工作区的 `logs_roots` 是显式登记目录，`discovered_logs_roots` 是自动找到的目录，`auto_logs` 控制扫描个人源码下的 logs/、runs/；两者合并后用于发现记录。

记录 POST 请求：`{run_path:已有运行绝对目录,title:可选显示名称,task_id:可选注册任务ID}`。服务器验证目录确有事件、配置、模型或任务 manifest。任务 ID 必须在工作区中注册；不能覆盖原始 manifest 中已存在且不同的 task ID。任务补充登记与移除状态都只写 UI 状态目录。

记录列表契约为 `run-record.schema.json`，新增 `task_id_source` 与 `removed`；标准本地日志契约为 `run-manifest.schema.json`，见 LOG_FORMAT.md。任务记录次数按有效、去重、task_id 完全匹配的列表统计；未知任务不猜测归属。

## 配置与日志关联约定

任务 config 表示当前源码配置，由所选源码的 load_env_cfg(task_id) / load_rl_cfg(task_id) 读取；不包含实际训练命令覆盖。source_notice 与 import_path 提供来源。下一次实验自动以同任务正在训练或当前查看记录的已保存参数作为编辑基线，缺项保留当前源码值；草稿保存 baseline，改动标识相对该基线比较，启动请求包含未改的继承值与用户修改。任务和工作区切换会清除旧基线。catalog/config 有自动失效的持久缓存，POST W/refresh 可强制重新读取。

runs 是工作区级库存，允许 task_id=null。任务下拉、任务页记录下拉和任务实测数据均按 task_id 完全匹配；null 记录禁止作为任务页默认记录。未归属记录可在历史中查看独立摘要，再由用户核对补充映射。

snapshot 是独立记录的实测摘要，不依赖所选任务默认配置。effective_config 来自该记录的 params/agent.yaml、params/env.yaml 和 SHA 校验的冻结 JSON；config_sources 标识来源，reward_weights 为保存的初始权重，current_reward_weights 仅来自 RewardWeight 事件，缺测为空对象；metrics 保留原始 tag/value/step/source_timestamp，缺测 null。前端更新任务页前同时核对 workspace_id、run_id、task_id，指标 quality=invalid 不显示为有效测量。独立摘要不混入注册默认配置。


## 3D 工作台接口

沿用 W 和 API v1 envelope。模型参数为 CPU 读取；仅启动会话会创建执行/渲染 worker。

| 方法和路径 | 功能 |
|---|---|
| GET W/models | 当前工作区模型库存（任务原生与用户导入） |
| POST W/models | 复制服务器 MJCF 与引用资源并登记，CPU 核对模型 |
| GET W/models/{model_id} | 编译后的模型细节、执行器配置与参数来源 |
| POST W/models/{model_id}/preview | 独立模型渲染会话；202；当前模型详情 UI 不调用 |
| GET W/runs/{run_id}/checkpoints | 该记录内全部保存的 .pt，不反序列化 |
| GET W/evaluation-profiles?task_id=… | 当前任务的固定测试协议 |
| POST W/visualizations/preflight | 校验记录、任务、模型、文件与测试参数，不启动 GPU |
| POST W/visualizations | 创建策略测试；202，异步初始化 |
| GET W/visualizations/{session_id} | 状态、来源、预算与最新帧号，刷新 lease |
| POST W/visualizations/{session_id}/controls | 202，接受白名单控制；不等于完成控制步 |
| GET W/visualizations/{session_id}/stream?after_seq=N | 持续二进制最新帧流，图片与诊断在同一包 |
| GET W/visualizations/{session_id}/frame?after_seq=N | 最新图片（JPEG/PNG，依据 Content-Type）；无新帧 204 |
| GET W/visualizations/{session_id}/state?frame_seq=N | 同一帧诊断，已淘汰 409 |
| DELETE W/visualizations/{session_id} | 空对象请求体，幂等停止自有会话 |

模型导入请求：`{name,xml_path,asset_root,task_id}`。后三个路径/来源字段中 xml_path 为必填服务器绝对路径，asset_root 和 task_id 可省略。空 task_id 表示独立 MJCF；绑定任务时严格核对原生模型接口，详情读取其真实执行器配置。保存只写 UI 状态目录。参数无法确认时为 null，force_range 不是功率。

策略启动和 preflight 请求：

```json
{
  "run_id": "run-…",
  "checkpoint_id": "pt-…",
  "task_id": "完整注册任务ID",
  "model_id": "native-…或model-…",
  "profile_id": "registered-play-v1",
  "seed": 42,
  "sim_seconds": 30
}
```

已归属记录必须和 task_id 一致。未知记录使用显式本次测试任务，返回 task_binding=explicit_test_only，不更新训练记录。model_id 必须属于当前工作区且绑定这个任务，独立未绑定模型不能启动策略测试。预检不声称网络和归一化已验证；它们在执行 worker 中严格加载。

控制请求：`{command_id,generation,action,mode?,dx?,dy?}`。action 为 pause/resume/step/reset/camera/task_command，camera mode 为 orbit/pan/zoom/reset/follow。generation 必须匹配，command_id 用于去重，dx/dy 为有限数且绝对值 ≤500。独立模型渲染只接受 camera。

独立图片响应头：X-Session-Id、X-Generation、X-Frame-Seq、X-Episode、X-Control-Step、X-Sim-Time。前端取得同 frame_seq 的诊断并核对 session/generation，不用最新状态替代旧画面的数据。最多保留 16 帧，未更新返回 204，不重复传图。

契约文件：checkpoint、evaluation-profile、model-detail、visualization-request、visualization-session、visualization-control、visualization-frame.schema.json。策略和模型详情的页面状态分别管理，不新增共用的任务/记录选择协议。

## 3D 持续流与 command 契约

`GET W/visualizations/{session_id}/stream?after_seq=N` 返回 `application/x-rl-frame-stream`，使用 HTTP chunked transfer。应用层每包为 **4 字节无符号大端 JSON 长度 + UTF-8 JSON + payload_size 字节图片**；HTTP chunk 和应用包的边界可能不同，客户端必须增量解包。JSON 的 kind 为 session/frame/heartbeat；session.data 为原会话契约，frame 包含原同帧身份、diagnostics、image_mime 和可选 telemetry。JSON 上限 256 KiB，图片上限 4 MiB。单会话至多两个流，2 秒心跳，慢消费者只读取最新帧；写入超时 10 秒，不持有物理或会话锁。状态包与帧包分别处理，不能把状态更新套到旧图片。

worker protocol.commands 列出 name、kind、class_name、supported、fields 和 notice。fields 包含 label/unit/range，可选 choices。未支持命令禁止下发。请求示例：

```json
{"action":"task_command","name":"twist","mode":"hold","values":[0.2,0,0],"generation":1,"command_id":"唯一ID"}
```

此例只适用于 protocol 明确声明 twist 为三维 velocity 且范围允许这些值的任务。SitStand 的 twist 是一维二选一目标，必须使用 `[0]` 或 `[1]`，不能复用速度向量。`mode=release` 交还该任务的原生采样，values 可省略。名称必须来自当前会话，维度、数值范围和选项由前后端同时检查。

202 的 accepted 只表示已接收。实际应用结果在同帧 diagnostics.commands 中返回 values、held、requested、applied_command_id；帧还带 last_command_id，相机确认带 last_camera_command_id。参数输入不修改注册配置、训练日志或模型权重。telemetry 返回实际 render_ms/encode_ms/snapshot_ms/policy_step_ms/realtime_factor/image_bytes；target_display_fps 是目标，不是测量。


## 训练 API

| 方法和路径 | 功能 |
|---|---|
| GET /api/v1/training/devices | GPU 物理编号/UUID、显存/利用率与训练开关，不初始化 CUDA |
| GET /api/v1/training/jobs | 总览内的队列和只读外部训练 |
| POST W/training/preflight | 校验任务、参数、GPU 和源码；不启动训练 |
| POST W/training/jobs | 显式提交新训练；201，可能先排队 |
| POST W/training/jobs/{job_id}/stop | 空对象；取消排队或停止 Web 自有任务 |
| GET W/training/jobs/{job_id}/log | 终端日志尾部，最大 32 KiB |
| POST W/training/jobs/{job_id}/record | `{run_id}`；人工关联外部进程的日志，不修改原文件 |

启动请求见 training-request.schema.json：`{task_id,base_config_revision,overrides,notes,gpu_index,request_id}`。参数路径与草稿相同，GPU 必选，请求标识在工作区内幂等。返回 training-job.schema.json，source 为 web/external，外部 can_stop=false。当前启动为 fresh / TensorBoard，不沿用历史 PT 或默认 resume。

状态为 queued/starting/running/stopping/completed/failed/stopped/cancelled。队列时间使用 Unix 秒，estimated_end_at、eta_seconds 缺测 null；worker 创建记录前 run_id=null，显示提交参数并等待日志。关闭服务保留训练；重启校验 PID/ticks/request，不重复启动；停止接口也能管理移除登记后的 Web 自有任务。
