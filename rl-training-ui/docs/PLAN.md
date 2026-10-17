# MicroDuck 强化学习可视化 UI 执行计划

日期：2026-10-09。状态：首版已实现并启动 CPU 预览；实际实现、验证与未完成范围见 docs/STATUS.md。未启动训练；3D 有界验证的实际进展与限制见 docs/STATUS.md。

## 当前下一阶段：3D 策略测试

执行细节以 [3D 策略测试页计划](3D_INTEGRATION.md) 为准。用户已明确：选某条实验记录的某个 `.pt` 在测试环境里看策略效果，相当于测试集，不要求恢复那次训练。

策略推理、物理、诊断和 MuJoCo 原生离屏渲染均在独立本地后端 worker；Web 接收图像、展示同帧数据并发送相机/控制输入。复用训练任务的 mjlab/MuJoCo-Warp 与执行器链路，测试场景/seed 固定以便比较。原“浏览器 Three.js 姿态回放优先”方案已由上述计划替代。

顺序为 P0 契约/选择 → P1 后端策略测试 → P2 原生渲染一致性 → P3 Web 交互 → P4 资源与对比。当前只完成计划，没有新增可运行的 3D 服务或启动仿真。

## 1. 目标与范围

建立一个独立的中文强化学习决策界面，帮助用户回答：现在训练的是哪个任务和策略、实际用了什么配置、近期发生了什么变化、下一次实验准备怎么调整。

主界面直接呈现：

- 用户选择的服务器工作区、真实注册任务 ID 和当前训练记录。
- 策略名称、算法、网络结构、训练轮数和运行状态。
- 顶部常用超参数，区分默认值、本次实际配置和下次训练草稿。
- 总奖励与关键奖励分项的近期摘要、课程变化和关键行为指标。
- 基线与当前实验的配置差异、用户判断依据和下一次实验备注。
- 对应 TensorBoard 的入口，以及配置、日志和 checkpoint 的来源。

**Web 的作用是方便人类决策，与 TensorBoard 一起使用。** TensorBoard 负责完整指标探索、详细曲线、多实验曲线对比、分布和直方图等分析。Web 保留少量关键趋势和摘要，把界面空间留给任务选择、配置解释、奖励调整与实验记录；不在第一版建设通用图表分析器。

视觉参考 `/home/renatus/web` 的颜色、字体和组件气质，页面内容与布局围绕 RL 重新设计。第一版包含工作区选择、完整决策界面、真实任务目录、配置草稿与只读实时监控。训练启动、停止、续训执行及 GPU 回放仍属于后续单独授权阶段。

UI 项目放在 `/home/renatus/rl-training-ui`。训练源码由用户在页面中选择自己的服务器工作区，支持多个工作区和最近使用记录；不将训练源码固定在 UI 项目内部，不因打开 UI 自动复制仓库。

## 2. 已核对的本地事实

| 内容 | 实际来源 | 实施方式 |
|---|---|---|
| 风格 | `/home/renatus/web/tokens.json`、`prototype/styles.css`、`review/components.png` | 提取 token，独立实现页面 |
| 任务注册 | `/home/renatus/microduck_sim/microduck_rl/src/mjlab_microduck/tasks/__init__.py` | 使用所选个人仓库加载后的注册表 |
| 注册表 API | 共享环境 `mjlab/tasks/registry.py` | `list_tasks()`、`load_env_cfg()`、`load_rl_cfg()`、`load_runner_cls()` |
| 任务配置 | 所选仓库 `src/mjlab_microduck/tasks/microduck_*_env_cfg.py` | 展示解析后的配置，不只扫描 Python 常量 |
| 启动方式 | `/home/renatus/mjlab/使用说明.md`、`mjlab.sh` | 一律经启动器加载个人源码 |
| 训练入口 | 共享环境 `mjlab/scripts/train.py` | 配置准备与实际训练分开，复用训练结构 |
| 训练记录 | `params/env.yaml`、`params/agent.yaml`、TensorBoard 事件 | 只读解析配置和已存在的指标 |
| 指标定义 | 共享环境 `rsl_rl/utils/logger.py` | 保留原始指标名称和单位 |

已从权威源码确认的任务示例是 `Mjlab-Velocity-Flat-MicroDuck`、`Mjlab-StandUp-Flat-MicroDuck`、`Mjlab-SitStand-Flat-MicroDuck`。它们仅用于说明；页面选项由所选个人仓库的注册表提供，不在前端维护固定清单。

Velocity 的当前源码示例：actor/critic 隐藏层 `(512, 256, 128)`、激活 `elu`、初始学习率 `1e-3`、熵系数 `0.01`、clip `0.2`、gamma `0.99`、lambda `0.95`、rollout 长度 `24`、保存间隔 `250`。这些数值不作为所有任务的统一默认值。

以下接入结论来自静态源码核对，尚未运行任务目录导出或训练测试。

## 3. 主界面布局

桌面以 1440 px 为设计基准，主工作区自适应，不使用展示站的大幅照片或宣传内容。

```text
┌────────────────────────────────────────────────────────────────────┐
│ MicroDuck RL  [工作区 ▼] [添加]      数据更新时间 / TensorBoard    │
├────────────┬───────────────────────────────────────────────────────┤
│ 训练总览   │ 任务 [Mjlab-Velocity-Flat-MicroDuck ▼]                 │
│ 配置草稿   │ 策略 [walk_baseline_v1]  PPO · 512 / 256 / 128         │
│ 历史记录   │ 本次完成 1250 / 5000 轮  状态  最近更新时间            │
│            ├───────────────────────────────────────────────────────┤
│ 可折叠     │ 常用超参：LR | env 数 | rollout | entropy | clip | seed│
│            │ 展开：gamma / lambda / epoch / batch / 保存间隔       │
│            ├───────────────────────────┬───────────────────────────┤
│            │ 关键指标与近期趋势        │ 奖励项 / 权重 / 参数     │
│            │ 奖励 / 行为 / 学习率      │ 初始值 / 实际值 / 草稿   │
│            ├───────────────────────────┴───────────────────────────┤
│            │ 基线与当前配置差异 / 变化依据 / 下一次实验备注       │
│            ├───────────────────────────────────────────────────────┤
│            │ 课程阶段 / checkpoint / 日志摘要 / 打开 TensorBoard │
└────────────┴───────────────────────────────────────────────────────┘
```

页面行为：

1. 页头选择工作区；首次进入提供“添加工作区”，输入服务器源码路径并验证。
2. 默认只展开最常改的超参数，用户可置顶自己常用的字段。
3. 切换任务或工作区时，未保存草稿提供保留、保存或放弃选择。
4. 工作区、任务与训练记录联动；当前实验的摘要、配置、奖励和 TensorBoard 入口保持一致。
5. 点击奖励项查看近期加权贡献、权重和参数；详细分析通过 TensorBoard 继续。
6. 数字输入支持科学计数法；浮点精度不因展示格式而丢失。
7. 运行配置只读，编辑生成“下次训练草稿”；保存后展示差异和保存位置。
8. 支持选择同一工作区内的基线实验，比较配置并记录这次调整的假设。
9. 暂停显示只冻结 Web 视图；恢复后同步数据，不暂停训练或 TensorBoard。
10. 展示样例、实时、历史、缺测和陈旧状态；缺测显示 `—`，不补零。
11. 第一版操作为“保存草稿”“导出配置”“查看启动命令”“打开 TensorBoard”。

在 1024 px 以下折叠导航，奖励面板移至曲线下方；手机将任务、策略、轮数和常用参数纵向排列。保持输入与按钮的正常字号，不通过缩小文字挤出空间。

## 4. 视觉实现

| 用途 | 值 |
|---|---|
| 页面底色 | `#F5F3EE` |
| 面板 | `#FFFEFA` |
| 正文 | `#21251F` |
| 次要文字 | `#656D62` |
| 分隔线 | `#DADDD3` |
| 主要操作和选中态 | `#F2B544` |
| 主奖励曲线 | `#466448` |
| 日志区域 | `#202620` |

使用 Manrope 展示英文标题，IBM Plex Mono 展示数字、任务 ID 与代码，中文使用系统字体回退。字体可从参考项目复制到新工作区，并保留对应 OFL 许可。

面板圆角 12 px，按钮 8 px，间距使用 4/8/12/16/24/32。以分区和细分隔线组织信息；关键趋势保持清晰，配置差异和决策依据优先展示。具备 hover、focus、disabled 状态、键盘操作和减少动态效果支持。

## 5. 工作区与字段语义

### 5.0 用户选择工作区

“工作区”指服务器上的个人 MicroDuck 源码根目录，应包含 `src/mjlab_microduck`。浏览器本机的目录上传选择器不能代替服务器目录选择。

添加表单包含：显示名称、源码根目录、用户明确指定的日志根目录、可选 TensorBoard 地址。已有工作区用下拉切换，显示完整路径与最近使用时间。

后端验证目录存在、实际解析路径、源码结构和可读性，再生成稳定的 `workspace_id`。同一真实路径不重复注册；用户选择上层目录时若发现 `microduck_rl/`，展示候选源码根并让用户选定。工作区信息保存到 UI 自己的 `state/workspaces.json`，不向所选源码目录写配置。

切换工作区只改变当前浏览器视图，不启动、停止或重启训练。不同浏览器页面可以分别查看不同工作区；后端不使用全局“当前工作区”变量。

任务目录、配置草稿、训练记录、指标订阅和缓存都按 `workspace_id` 隔离。Python 任务注册探测对每个工作区使用独立子进程，不在长期驻留进程里更改 `PYTHONPATH` 后复用已导入模块。

`/home/renatus/microduck_sim` 与共享环境目录是受保护来源，不作为可执行训练工作区。用户未选择个人源码时保持空状态，不自动选择旁边的仓库或扫描其他人的实验。

工作区路径、日志根目录与 TensorBoard 映射由后端负责核对。普通任务、草稿和指标请求仅传 `workspace_id`，不反复传任意文件路径。读取目录的边界以解析后的真实路径检查，避免符号链接越界。

### 5.1 任务、策略与轮数

| UI 字段 | 数据来源或映射 | 规则 |
|---|---|---|
| 训练任务 | 注册表 `task_id` | 展示、保存、启动命令完全使用同一个 ID；禁止自由填写未注册任务 |
| 策略名称 | UI 的 `policy_name`，默认取 `agent.run_name` | 自定义名称保存到 manifest；生成新训练配置时同步为 `agent.run_name` |
| 实验分组 | `agent.experiment_name` | 独立展示和编辑，决定实验目录分组 |
| 算法 | `agent.algorithm.class_name` | 从实际配置读取 |
| 策略结构 | `agent.actor`、`agent.critic` | 显示网络类型、隐藏层、激活和归一化配置 |
| 本次计划轮数 | `agent.max_iterations` | 指本次新增的 PPO 更新次数 |
| 本次已完成轮数 | 已记录的迭代完成事件 | 与原始 iteration 索引分开，不直接把索引当数量 |
| 原始 iteration | 日志 step / runner 记录 | 保留框架的原始编号 |
| 续训起点 | 所选 checkpoint 对应记录 | 无法确认时显示未知，禁止猜测累计训练量 |

当前 runner 从 `start_it` 开始执行 `max_iterations` 次更新。例如起始 iteration 为 1000，本次新增 500 次，日志索引为 1000 至 1499；UI 应显示“本次完成 500 / 500”，原始 iteration 为 1499。

### 5.2 高频超参数

| UI 名称 | 配置路径 | 位置 |
|---|---|---|
| 并行环境数 | `env.scene.num_envs` | 顶部 |
| 计划训练轮数 | `agent.max_iterations` | 任务摘要 |
| 初始学习率 / 当前学习率 | `agent.algorithm.learning_rate` / `Loss/learning_rate` | 顶部，分别标注 |
| 学习率调度 | `agent.algorithm.schedule` | 顶部展开 |
| Rollout 长度 | `agent.num_steps_per_env` | 顶部 |
| 熵系数 | `agent.algorithm.entropy_coef` | 顶部 |
| PPO clip | `agent.algorithm.clip_param` | 顶部 |
| Seed | `agent.seed` | 顶部 |
| Gamma / GAE lambda | `agent.algorithm.gamma` / `agent.algorithm.lam` | 顶部展开 |
| 更新 epoch / mini-batch 数 | `agent.algorithm.num_learning_epochs` / `num_mini_batches` | 顶部展开 |
| 目标 KL / 梯度裁剪 | `desired_kl` / `max_grad_norm` | 高级配置 |
| 保存间隔 | `agent.save_interval` | 顶部展开 |
| 网络结构 / 观测归一化 | `agent.actor`、`agent.critic` | 高级配置 |
| 命令采样范围 / 随机化 / 课程 | `env.commands`、`env.events`、`env.curriculum` | 高级配置 |

每个可编辑字段记录配置路径、类型、允许范围、来源和默认值。正整数、有限浮点、枚举和字符串分别校验；文件与目录名称校验为安全名称。未知字段可只读展示，不直接开放任意对象构造。

### 5.3 奖励面板

按 `env.rewards` 动态生成列表，每项展示：

- 原始奖励名称、函数名称和来源模块。
- 初始权重、已确认的当前权重、下一次训练的草稿权重。
- 可编辑的标量参数，例如 `std`、`target_height`、`command_threshold`。
- 最近加权日志值和历史曲线。
- 已禁用、课程管理和缺测状态。

嵌套的实体选择器、函数和复杂对象先只读展示。课程管理的权重同时展示阶段，编辑时提示后续阶段可能覆盖初始权重。

`Episode_Reward/<term>` 保持“加权分项”语义。权重为零时该日志不能反映原始行为，UI 不通过除以权重伪造未加权指标；分项与总奖励可能使用不同的汇总方式，不强行将分项之和等同于总奖励。

只展示已明确记录的实际运行权重；没有采集时显示“未采集”。惩罚项的符号由函数语义和配置标注共同确定，不能依据权重正负自动判定奖励设计错误。

## 6. 技术结构

第一版沿用参考项目能离线运行的方式：原生 HTML/CSS、JavaScript ES modules、Canvas/SVG 曲线，Python 标准库提供本地 HTTP API 和 SSE。无需修改共享 Python 环境，也不依赖 CDN。

训练框架相关读取放在每个工作区独立的探测子进程中，经启动器加载个人源码；Web 服务本身不导入 torch、MuJoCo 或训练包。探测设置 `PYTHONDONTWRITEBYTECODE=1`，避免向所读取源码和共享环境写入字节码。

建议文件结构：

```text
/home/renatus/rl-training-ui/
├── README.md
├── web/
│   ├── index.html
│   ├── styles/{tokens,layout,components}.css
│   ├── js/{app,api,state,charts,forms}.js
│   ├── js/views/{overview,drafts,history}.js
│   └── assets/fonts/
├── server/
│   ├── app.py
│   ├── workspaces.py
│   ├── catalog.py
│   ├── drafts.py
│   ├── runs.py
│   ├── events.py
│   └── schemas.py
├── adapters/
│   ├── catalog_probe.py
│   ├── tensorboard_reader.py
│   ├── training_entry.py
│   └── telemetry.py
├── tools/
│   ├── create_training_workspace.py
│   └── validate_cpu.py
├── fixtures/
│   ├── catalog.json
│   ├── run.json
│   └── metrics.jsonl
├── contracts/schemas/        # 前后端共享 JSON Schema
├── docs/{PLAN,API,REALTIME,TENSORBOARD}.md
├── state/
│   ├── workspaces.json
│   └── workspaces/{workspace_id}/{catalog,drafts}/
├── tests/
└── licenses/
```

其中 `training_entry.py` 和 `telemetry.py` 在配置预览和监控完成后实现；真实训练执行属于单独授权阶段。

### 6.1 前后端职责

前端负责页面、用户选择、草稿输入、配置差异、指标摘要和决策备注。后端负责工作区验证、真实任务注册、有效配置解析、字段校验、日志读取、数据归属和实时推送。前端不执行 Python、不直接读服务器文件、不推断训练状态。

共同契约在 `contracts/schemas/` 定义 workspace、task、field、draft、run、metric、event 和 error 的 JSON Schema；`docs/API.md` 记录字段含义、接口样例和兼容规则。开发顺序为先约定契约与 fixture，再实现后端，再绑定前端；双方不得各自维护同名但含义不同的字段。

接口约定：

- 所有接口使用 `/api/v1`，JSON 字段使用 `snake_case`，保持原始 task ID 和指标 tag。
- 时间使用 UTC 的 ISO 8601 字符串，页面按用户时区展示；原始 TensorBoard wall time 保留来源。
- 缺测使用 `null`，附带 `quality` 和原因；不输出 NaN/Infinity，不将未知状态转成成功或零值。
- 配置字段包含 `path`、`type`、`default_value`、`effective_value`、`editable`、允许范围和来源；草稿值独立保存。
- HTTP 成功响应统一包含 `schema_version`、`request_id` 和 `data`；错误响应包含 `schema_version`、`request_id` 和 `error`。
- `error` 提供 `code`、可读的 `message` 和按配置路径定位的 `field_errors`。格式错误返回 400，资源不存在返回 404，配置版本冲突返回 409，字段校验失败返回 422，数据源不可用返回 503。
- 草稿提交携带 `base_config_revision` 和 `draft_revision`；版本不一致时要求重新查看差异，不默默覆盖。
- 工作区接口返回 `capabilities`，第一版的 `can_execute_training` 恒为 false；前端据此决定可用操作。
- Web 与 API 同源。服务默认只监听 `127.0.0.1`，通过 VS Code 或 SSH 转发访问；写入接口检查来源，日志按文本展示。

### 6.2 API 清单

以下表格用 `W` 表示 `/api/v1/workspaces/{workspace_id}`；所有 task/run/draft 都归属于这个工作区。

| 接口 | 用途 |
|---|---|
| `GET /api/v1/workspaces` | 工作区列表与能力 |
| `POST /api/v1/workspaces` | 验证并注册用户输入的源码目录、日志根和 TensorBoard 地址 |
| `PATCH W` | 更新显示名称和数据源映射，进行版本校验 |
| `POST W/refresh` | 刷新该工作区的任务目录与来源指纹，不创建仿真环境 |
| `GET W/catalog` | 真实任务列表、配置目录版本和探测状态 |
| `GET W/tasks/{task_id}/config` | 默认配置、奖励和字段 schema |
| `POST W/drafts`、`GET W/drafts/{draft_id}` | 保存和重新加载下一次实验草稿 |
| `PATCH W/drafts/{draft_id}` | 按版本保存修改与用户实验备注 |
| `POST W/drafts/{draft_id}/preview` | 有效配置、差异和待执行命令，不创建环境 |
| `GET W/runs`、`GET W/runs/{run_id}` | 训练记录列表、配置快照、状态和 checkpoint 元数据 |
| `GET W/runs/{run_id}/snapshot` | 原子读取当前摘要及对应事件游标 |
| `GET W/runs/{run_id}/metrics` | 仅查询摘要所需的 tag 与近期窗口，限制点数 |
| `GET W/runs/{run_id}/events` | SSE 推送该 run 的新增摘要、状态和来源变化 |
| `GET W/runs/{run_id}/tensorboard` | 已配置的访问地址、准确运行标识与映射状态 |

最小训练摘要响应：

```json
{
  "schema_version": 1,
  "request_id": "req-demo-001",
  "data": {
    "workspace_id": "ws-demo",
    "run_id": "run-demo",
    "task_id": "Mjlab-Velocity-Flat-MicroDuck",
    "policy_name": "walk_baseline_v1",
    "source": "fixture",
    "run_state": "unknown",
    "connection_state": "connected",
    "server_time": "2026-10-09T04:00:00Z",
    "last_metric_at": null,
    "cursor": "stream-demo:18",
    "iteration": {
      "raw_index": 1249,
      "start_index": 0,
      "completed_this_run": 1250,
      "planned_this_run": 5000
    },
    "metrics": [
      {
        "tag": "Train/mean_reward",
        "value": null,
        "quality": "missing",
        "source_timestamp": null,
        "observed_at": null
      }
    ]
  }
}
```

示例数值仅用于原型，需标记“样例”。真实记录保存源码路径、提交与 dirty 状态、配置指纹、采集时间和来源。旧记录无法确认 task ID 或策略名称时显示未知并支持人工关联，不根据目录名称猜测。

工作区切换时前端关闭旧 SSE，取消旧 HTTP 请求并增加本地选择版本。只有 `workspace_id`、`run_id` 和选择版本仍匹配的响应才更新界面，迟到响应不得覆盖新工作区。

### 6.3 实时数据约定

实时更新优先复用训练已经产生的 TensorBoard 事件文件：训练 writer 写入事件 → 后端增量读取 → SSE 推送 → 前端局部刷新。新轮数、奖励摘要、实际学习率与课程变化有数据时更新；没有新数据时保持上次值和时间戳。

**刷新目标**：事件完整落盘后通常在 1–2 秒内进入 Web 视图，作为待验证的目标，不能当作已实测性能。总延迟包含训练迭代耗时、writer 写盘间隔、后端读取和浏览器刷新。已静态核对的标准 logger 设置 `flush_secs=10`，因此读取已有日志不能承诺每轮完成后立刻显示；不通过提高页面刷新频率掩盖写盘延迟。

不为 Web 复制完整标量记录体系。如果以后用户需要低于 writer 写盘间隔的反馈，可在个人适配器中额外输出轻量运行摘要和状态，不能悄悄改变现有 logger 或重启正在运行的训练。

订阅协议：

1. 先请求 `snapshot`，获得摘要和同一快照对应的 `cursor`。
2. 再订阅 `events?after=<cursor>`；后端回放游标之后的事件，再持续推送，避免快照与订阅之间漏数据。
3. SSE 事件使用 `id` 和一致的 payload 游标；包含 `schema_version`、`workspace_id`、`run_id`、`event_type`、`observed_at` 与 `data`。
4. 事件类型为 `metrics_updated`、`run_state_changed`、`config_observed`、`source_stale`、`snapshot_required`。事件 ID 独立于训练 iteration；重连和续训重复 step 不能导致误去重。
5. 自动重连支持 `Last-Event-ID`；后端依据游标回放，前端按事件 ID 去重。回放游标过期或来源重置时发送 `snapshot_required`，重新获取快照。
6. 每 10 秒发送心跳，表明 Web 数据连接仍在，不据此认定训练仍在运行。训练状态、连接状态和指标新鲜度分别展示。
7. 后端共享同一 run 的事件读取器，缓存和每个客户端队列有上限；慢客户端需要重新取快照，不无限堆积数据。
8. 前端最多每 250–500 毫秒合并刷新一次摘要；暂停显示和页面恢复都可通过新快照对齐，训练记录继续由原 writer 保存。

可用 `run_state` 为 `unknown/starting/running/completed/failed/stopped`。已有日志缺少可靠生命周期记录时显示 `unknown`；“一段时间没有新指标”显示为数据陈旧，不自动推断已停止或失败。陈旧阈值随已知采样/写盘节奏配置，界面显示最后数据时间。

### 6.4 与 TensorBoard 的分工

| 能力 | Web | TensorBoard |
|---|---|---|
| 工作区、注册任务、策略与实际配置 | 主入口 | 参考已有文本或超参记录 |
| 高频超参、奖励草稿与配置差异 | 主入口 | 读取原有记录 |
| 当前状态与少量关键趋势 | 展示摘要并附来源 | 提供完整曲线 |
| 多实验详细曲线、tag 搜索、直方图、分布 | 打开 TensorBoard | 主入口 |
| 实验假设、调整理由与下一次配置 | 保存用户备注和草稿 | 保持原分析职责 |

两者读取同一份训练日志，Web 不搬运、删除或替换 TensorBoard 事件，不接管 TensorBoard 服务生命周期。已有 TensorBoard 地址由用户登记，第一版不自动启动或停止它。

Web 提供“打开 TensorBoard”和“复制运行标识”。只有经过验证的运行筛选链接才用于直接定位具体 run；否则打开配置的地址并显示可复制的精确运行标识。地址与日志根的映射未确认时明确标记，不宣称已定位对应实验。

若当前 writer 没有产生可读 TensorBoard 事件，先报告并支持已存在的 JSON/JSONL 数据源；不自行更改用户的 logger。轻量运行状态与配置快照可作为补充数据，不重复实现完整指标平台。

决策摘要表达观察事实，例如“最近窗口主任务奖励下降，同时课程权重改变”，给出对应指标与配置来源。总奖励上涨不等同于行为成功；缺少成功率或任务行为指标时明确显示未采集。第一版不自动生成未经验证的训练成功结论，也不自动执行调参。

## 7. 按顺序执行的实施阶段

### P0：冻结契约和工作区选择方式

1. 保留本计划，建立独立 UI 目录与 `contracts/schemas/`。
2. 定义 workspace/task/field/draft/run/metric/event/error schema 和有效 fixture，完成 `docs/API.md`、`REALTIME.md`、`TENSORBOARD.md`。
3. 实现添加工作区表单和后端验证，保存源码路径、显式日志根目录与可选 TensorBoard 地址。
4. 实现稳定 ID、真实路径检查和每工作区独立探测；不自动复制源码或选择其他人的仓库。
5. 若用户另行选择“创建个人副本”，再从权威源只读复制必要源码与资源到新目录，排除环境、缓存、日志、checkpoint 和旧 Git 目录，已有目标不覆盖。
6. 提取视觉 token 和字体许可到 UI 工作区。

交付：共享契约、接口文档、工作区选择与独立 UI 基础。

验收：用户能自行注册、选择和切换工作区；不向训练源码写 UI 状态；前后端字段、版本、错误和数据归属一致。

### P1：完成可浏览的决策主界面

1. 实现页头工作区选择、导航、任务与策略摘要、轮数和顶部超参条。
2. 实现关键指标近期趋势、奖励列表、配置差异、实验备注和 TensorBoard 入口。
3. 使用标记清楚的 fixture 演示不同工作区、不同实验、缺测和陈旧状态。
4. 实现桌面、平板和手机布局，保留键盘焦点与数字对齐。
5. 近期趋势提供简单悬停读数和缺测断段；详细图表分析交给 TensorBoard。

交付：无 GPU 的可交互决策原型。

验收：主界面便于查看当前实验和准备下一次调整；字段齐全、风格符合参考；不引入原站内容或通用指标分析器；样例来源明确。

### P2：接入真实注册任务和默认配置

1. `catalog_probe.py` 仅导入任务注册并调用公开注册表 API，不创建环境，不执行 `play` 或 `train`。
2. 通过启动器在用户选择的个人仓库运行独立探测，按 `workspace_id` 保存任务目录、配置元数据和来源指纹。
3. 记录 `mjlab_microduck` 实际导入路径，确认优先加载所选仓库的 `src/`。
4. 刷新目录时核对任务 ID；切换任务同时刷新算法、网络、超参和奖励。
5. 对自定义函数保留模块与名称，复杂对象只读展示；未知序列化类型报告具体配置路径。
6. 注册异常时保留该工作区上次成功目录并标记失效，不退回其他工作区或写死的任务列表。

交付：动态任务选择器和真实默认配置展示。

验收：UI 任务集合与同一工作区 `list-envs` 一致；同名任务在两个工作区的配置不串用；核对至少两个任务；不进行仿真初始化。

### P3：实现超参、奖励草稿和配置预览

1. 按字段 schema 生成输入，支持常用字段置顶与恢复该任务默认值。
2. 奖励编辑支持权重与允许的标量参数，课程阶段和复杂对象先只读。
3. 草稿保存为 JSON override，记录 workspace ID、task ID、配置指纹与字段路径，并保存用户的实验假设和修改理由。
4. 预览时先加载注册表的深拷贝配置，再按白名单应用 override，输出完整有效配置。
5. 对标准字段生成可复制的启动命令；奖励等复杂覆盖通过本地 `training_entry.py` 载入草稿后应用，避免依赖不确定的 CLI 嵌套字典支持。
6. 明确标记草稿尚未作用于当前训练；按契约校验工作区、任务、配置版本与草稿版本。

交付：可保存、重新载入、导出和比较的训练配置草稿。

验收：保存后重开页面值一致；有效配置与草稿逐项匹配；注册表默认对象不受草稿影响；配置预览不创建环境、不写训练日志。

### P4：复用训练日志，接入实时摘要与 TensorBoard

1. 仅扫描当前工作区显式指定的日志根目录，安全解析配置和增量读取 TensorBoard 事件。
2. YAML 不执行 Python 对象标签；无法安全解析的部分标为不可用。
3. 核对已有 TensorBoard/YAML 读取依赖和 writer 实际输出，缺失时报告，不自行安装或改变 logger。
4. 为任务选择少量决策指标，展示总奖励、主任务分项、episode length、实际学习率和课程变化；其他分析保留在 TensorBoard。
5. 实现原子快照、游标回放、SSE 心跳、断线恢复和每工作区数据隔离；缓存和队列有界。
6. 建立 TensorBoard 地址与日志根映射，提供打开入口和准确运行标识。
7. 显示来源、最后数据时间和未知运行状态；展示 checkpoint 元数据，不反序列化 checkpoint 或运行策略。

交付：只读实时决策摘要、关键近期趋势和 TensorBoard 联动入口。

验收：摘要与原始事件一致；页面不漏掉快照之后的新事件；工作区切换后的迟到消息不会串入；总延迟说明真实；TensorBoard 日志和服务保持原使用方式。

### P5：补齐新训练的配置与轻量状态适配

1. 实现独立训练入口：加载任务配置 → 校验并应用草稿 → 写 manifest → 调用既有训练结构。
2. 显式传入输出路径，保持共享包和现有日志 writer 不变；完整标量继续由原 writer 记录。
3. 在个人适配器中补充运行生命周期、配置来源、迭代完成次数和当前课程权重，按契约输出轻量状态，不复制全量 TensorBoard 指标。
4. 记录续训 checkpoint 和原始索引，可靠区分本次完成次数与全局 iteration。
5. 对未接入适配器的现有训练只读观察，不自动附加、重启或修改其进程。
6. CPU 验证采用有效 fixture 和假 logger，确认保留原 writer 调用；本阶段不执行真实训练。

交付：个人训练入口、轻量状态和配置来源协议。

验收：模拟状态能驱动摘要；默认指标来源仍是原训练记录；实际值、初始值和草稿值可追溯；测试输出可定向到工作区之外。

### P6：CPU 联调与交付

1. 对契约一致性、多工作区隔离、配置覆盖、奖励课程和事件读取进行有针对性的 CPU 检查。
2. 使用有效 fixture 验证轮数统计、缺测、快照与订阅衔接、断线恢复、工作区快速切换和原 writer 保留，不安排预期失败的冒烟 RED 测试。
3. 检查主要浏览器布局和交互，若无法运行浏览器则明确记录未完成的视觉验证项。
4. 完成 README：页面选择工作区、端口转发、TensorBoard 联用、实时延迟、字段语义和故障信息。
5. 清点写入位置，确认测试日志、临时数据和缓存没有进入工作区或公共目录。

交付：可直接启动的决策 UI、工作区选择、配置草稿、实时摘要、TensorBoard 入口和接口文档。

验收：不需要新装 Python 包即可启动基础 UI；数据源切换明确；所有真实字段来自可核对来源；GPU 相关行为没有被自动触发。

### P7：获得单独授权后验证训练执行

1. 如用户需要在 UI 中执行训练，再加入明确的“启动训练”“续训”“停止训练”入口。
2. 控制范围限于 UI 自己创建且记录身份的进程，不按名称搜索并终止其他人的任务。
3. 不提供未经实现验证的“暂停训练”；停止与保存 checkpoint 分别说明能力和结果。
4. 先在个人源码工作区做 64 envs / 5 iterations 的可行性冒烟，关闭视频生成。
5. 所有冒烟训练日志、checkpoint 和框架调试输出定向到独立 `/tmp` 目录；不能直接调用会把日志写到仓库的默认入口。
6. 用户另行授权后，才开展较长训练、策略回放、仿真或 GPU 渲染。

这一阶段不影响 P0–P6 的 UI 交付。

## 8. 实施后应支持的命令

以下启动接口已实现。当前实现与验证状态以 docs/STATUS.md 为准。

仅展示样例界面：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 /home/renatus/rl-training-ui/server/app.py \
  --mode fixture --host 127.0.0.1 --port 5180
```

选择真实工作区并只读监控：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 /home/renatus/rl-training-ui/server/app.py \
  --mode readonly --host 127.0.0.1 --port 5180
```

启动后在页面添加自己的服务器源码根目录、日志根目录和已有 TensorBoard 地址。后端根据该注册信息调用启动器进行目录探测，不要求用户每次重启服务换 `--repo`。

CPU 联调，使用有效 fixture，日志写入新建临时目录：

```bash
RL_UI_CHECK_DIR="$(mktemp -d /tmp/rl-ui-check.XXXXXX)"
PYTHONDONTWRITEBYTECODE=1 python3 /home/renatus/rl-training-ui/tools/validate_cpu.py \
  --contracts /home/renatus/rl-training-ui/contracts/schemas \
  --fixtures /home/renatus/rl-training-ui/fixtures \
  --output-dir "$RL_UI_CHECK_DIR"
```

真实注册与日志联调仅在用户明确指定的工作区执行；不自动扫描其他人的目录，不自动启动 TensorBoard 或训练。

## 9. 实施约束与完成标准

- `/home/renatus/microduck_sim` 只作为只读来源，禁止修改、格式化、训练或删除。
- 不修改 `/home/renatus/web`，只参考其设计并按许可复制必要字体。
- 不修改共享环境，不执行 `uv sync`、`uv add`、`pip install/uninstall`；依赖异常先报告。
- 仅修改本项目新建工作区；不处理其他人的文件、日志、模型或进程。
- 无明确授权不启动训练、仿真、渲染或长时间 GPU 任务。
- 冒烟日志放在新建 `/tmp` 目录，不在工作区生成日志；不做预期失败的 RED 冒烟。

第一版完成时，用户能够自行选择工作区与真实任务，看到策略名称、准确轮数与实时摘要，比较实验配置、调整超参和奖励草稿，记录下一次实验的理由，并打开对应 TensorBoard 继续分析。前后端遵循同一契约，数据来源、延迟和不同工作区之间的边界清楚。


## 本轮补充（2026-10-09）

已实现工作区编辑/移除、日志自动发现和手动登记/移除/恢复、旧日志 Web 任务归属、任务选择器记录次数、超参默认/待保存/已保存标识与逐项恢复。删除仅影响 Web 登记，保留源码、日志、模型和训练进程。

本地日志规范、UUID 身份、有效配置快照与独立元数据钩子见 docs/LOG_FORMAT.md、contracts/schemas/run-manifest.schema.json、integration/run_manifest.py。后端分层规则和 CPU 依赖边界检查见 docs/ARCHITECTURE.md。3D 接入步骤见 docs/3D_INTEGRATION.md；本轮未接入现有训练启动器；3D 工作台、模型详情与独立策略测试接口已实现，CPU/浏览器已验证，真实 GPU 画面仍待验收。


统一下拉组件已实现：纸色菜单、墨绿选中态、独立次数标签、任务 ID/工作区路径说明，支持键盘和弹层资源清理；不修改后端选择协议。
