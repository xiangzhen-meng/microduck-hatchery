# 3D 工作台：实施与验收

2026-10-10。已完成紧凑模型分类、任务 command、持续帧传输和渲染快照分离。CPU 与页面验证通过；用户本轮选择不运行 GPU，新版真实帧率、推理效果及物理一致性仍待运行验收。此前一次有界冷初始化检查未取得首帧，不作为新版的通过证据。

## 页面职责

“3D 工作台”包含两个独立页签：

| 页面 | 内容 | 选择状态 |
|---|---|---|
| 策略测试 | 本次测试任务、对应模型、策略、实验记录、任意已保存 .pt、seed、时长、运行窗口及同帧诊断 | 独立保存任务、模型、记录与 .pt 选择 |
| 模型详情 | 模型库、模型导入、关节限位、执行器配置、延迟、功率限制与来源 | 独立选择模型；不依赖测试任务、记录或 .pt |

策略页上方依次为任务/模型选择、策略与 PT 选择，之后是观察窗口；窗口右侧只保留同帧诊断。奖励分项、command、机体摘要、测试条件和动作状态位于窗口下方，横跨内容区。command 默认显示快捷按钮，具体目标与快捷速度可以展开编辑，分量横向排列，窄屏自动换行。奖励分项采用紧凑的横向多列列表，桌面三列、较窄页面两列、手机一列；长列表有独立滚动区域。

模型详情不显示策略测试窗口、同帧诊断、测试条件、奖励或运行按钮。它的模型选择不覆盖策略测试里的模型。两者使用同一模型库存与只读参数接口，页面状态与布局分别维护。切到模型详情时暂停正在运行的本页策略测试，返回后由用户恢复。

模型详情中的“配置来源任务”只用于导入时读取任务的执行器及初始配置并核对接口，不是策略测试选择器。纯 MJCF 可以独立导入；未提供的限值保持未知。

## 测试目标与数据来源

策略测试相当于固定测试集：运行某个 checkpoint，观察其当前效果。它不要求恢复历史并行环境、优化器、训练课程、完整 RNG 或训练轨迹。训练草稿不会自动应用到测试环境。

- 环境来自所选个人工作区的 `load_env_cfg(task_id, play=True)`，保留动作、观测、BAM/backlash、事件、噪声、物理步长与 decimation。
- `registered-play-v1` 使用一个环境、固定 seed、确定性策略，关闭课程和训练记录器，终止后暂停，初始训练计数为 0。
- 策略构建优先使用记录保存的 `params/agent.yaml`；缺失项从注册配置补充并列出来源。YAML 只安全解析允许的结构。
- 使用注册 runner 或 `MjlabOnPolicyRunner`，严格载入 actor 和归一化参数，不调用 `learn()`，不初始化训练 writer。
- 默认 30 仿真秒，页面可选 1–120 秒；10 分钟墙钟保护。设备由服务 `--evaluation-device cuda:N` 指定，不自动换卡。
- 已归属记录必须和测试任务完全一致。未知 task_id 记录单列，用户显式指定本次测试任务；选择只影响测试，不写回历史归属。

checkpoint 清单只扫描当前记录内全部 `.pt`，不逐个反序列化。显示文件名、大小、修改时间与可加载状态；`model_N.pt` 中的 N 只用于排序。开始时将所选文件只读复制到 UI 自有会话目录，并验证文件签名和 SHA256，训练过程中覆盖原文件不会替换正在测试的权重。

## 模型导入与参数

入口位于模型详情。输入服务器上的 MJCF/XML 路径、可选资源根目录和可选配置来源任务。服务复制引用的 XML、mesh 和 texture 到 UI 模型库；不修改原文件，不执行浏览器上传或扫描其他工作区。

模型库存按工作区注册的任务 ID 提供原生模型，不按名称是否包含 MicroDuck 筛选。飞特工作区的 `Mjlab-Velocity-Flat-XgoDuck` 可直接选择“任务原生机体”。手动导入同一模型时，XML 为 `/home/renatus/microduck-sim-feetch-czq/src/mjlab_microduck/robot/xgoduck/robot_walk.xml`，资源根目录可留空（默认 XML 所在目录，包含 assets），配置来源选择该 XgoDuck 任务。

任务原生模型由注册 `EntityCfg` 构建并经过其 spec 编辑和执行器配置后编译，参数不是未经编辑的 XML 文本。绑定任务的导入模型先核对关节类型/顺序、body 层级、site/geom 和执行器接口；仅替换该任务的模型 spec，继续使用真实任务的动作映射、BAM 和执行器逻辑。

详情采用共享表头的紧凑分组列表，保留部位筛选、驱动/被动筛选和名称搜索。概览合并成一行，关节附加字段、完整驱动配置和执行器输出表按需展开，不为每个关节或执行器创建卡片。结构分组只用于浏览；驱动关系取自编译模型的 transmission，不从名称猜测。

参数读取由 CPU 子进程完成，不创建仿真环境或 GL 上下文。详情缓存随 Python 配置、MJCF 和模型资源文件签名失效。输出包括关节位置范围、执行器 force/control 范围、BAM 配置及 delay；未提供的速度、单关节功率和总功率限制为 null。力矩/输出范围不能冒充功率。

驱动与延迟页以紧凑列表展示 BAM 型号、实际加载的电机控制器、K_P/K_D、供电和压降范围、PWM/电流限制、K_t、电阻、惯量与目标限速；摩擦辨识参数和来源文件/SHA 可展开。BAM 固件 K_P 与传统 PD 增益分别标明，缺少独立 K_D 不填零；电气阻尼 K_t²/R 明确标为推导值，不代表运行增益或固件 D 项。电机 JSON 变化也会使模型详情缓存失效。

已只读核对 CZQ SitStand 原生模型：15 个关节（含自由基座）、14 个执行器、质量约 0.737243 kg、BAM 命令延迟 3–6 个物理子步，对应 15–30 ms。总功率和单关节功率没有配置，保持未知。导入 GroundContact 模型的编译 SHA 与原生模型一致，原 XML 字节保留。

## 计算与物理边界

| 能力 | 执行位置 |
|---|---|
| checkpoint、观测归一化和策略推理 | 独立后端 worker |
| 动作映射、执行器、MuJoCo-Warp 步进、奖励和终止 | 同一个真实任务测试环境 |
| 原生 MuJoCo 相机、离屏渲染和 JPEG 编码（保留 PNG 支持） | 后端 worker |
| 图片显示、参数展示、控制和指针输入转发 | Web 前端 |

浏览器不加载模型权重、不运行物理引擎或运动学，也不从 qpos 自己画机器人。拖动旋转、平移、缩放、跟随发送相机请求，由后端重新渲染。

物理线程把实际随机化模型字段、qpos/qvel/act/ctrl/mocap 等状态打包为一次 GPU→CPU 传输，生成独立的只读快照。独立渲染线程持有 MuJoCo 模型/数据副本和 GL 上下文，最多保留一个待渲染快照；`mj_forward` 仅用于画面，不作用于物理环境。渲染刚体位置与实际环境位置做容差检查，误差写入诊断。接触、奖励和终止来自环境管理器，不能由渲染副本替代计算。

每帧及其诊断绑定 `session_id/generation/frame_seq/episode/control_step/sim_time`。持续 HTTP 二进制流把图片和同帧诊断一起传输，不再每帧串行请求状态、图片和诊断。浏览器仅解码最新待显示图片到 2D canvas；旧的异步解码不能覆盖新会话。保留的独立 frame/state 接口仍核对身份，缓存淘汰返回 409。显示慢时只丢旧画面，不能改物理 dt 或跳过控制周期。

同帧诊断显示实际 command 与手动保持/任务采样状态。速度 command 的 x/y/yaw 目标和实际速度均采用任务跟踪使用的机体坐标系，线速度单位 m/s、yaw 角速度单位 rad/s；有符号误差为实际减目标。目标、实际速度及统计与物理状态一起打包为不可变快照，前端只展示。可展开本回合三轴 MAE/RMSE，每个控制步累计一次，统计包含本回合中的 command 变化；暂停、相机操作和显示丢帧不改变样本数，重置清空。姿态/位姿 command 不伪装成速度目标，缺测显示未知。

暂停停止推理与物理步进，允许相机交互；单步执行一次完整 decimation 控制周期。重置按同一 seed 重建测试初始条件，增加 generation，重试指令按 command_id 去重。终止后保留终止状态，不自动 reset。

## 任务 command

策略页从 worker 的真实 command manager 读取支持项及注册范围。当前明确适配 UniformVelocityCommand / VelocityCommandCommandOnly、SitStandCommand 和 UniformPoseCommand；未适配类型、带命令历史/延迟/噪声的观测保持原生行为，不显示可操作输入。

- 页面快捷目标：速度任务提供前进、后退、左/右移、左/右转和停止移动；姿态任务按原生选项提供站立、坐下。点击直接下发，不需要再点击提交。具体目标、实际 command 和快捷速度默认收起，可展开修改。快捷速度是页面预设，初值为 `min(0.5, 该轴最大允许幅度)`，不是训练日志数据；每个方向再按注册范围限幅，其余速度置零，不可用方向不显示。修改快捷速度只改变按钮预设，不立即下发。
- 速度：机体前进、横移和转向角速度，单位来自适配的任务定义。RelativeHeadingVelocityCommand 尚未适配，不把 heading error 冒充角速度。
- 起坐：站立为 0、坐下为 1。保持任务原生 alpha 渐变与 ramp_s，不直接设置关节或改姿态。
- 位姿：按注册维度和范围下发；head_pose 的四个分量来自任务源码。

下发后在控制步之间应用手动目标，冻结该 command 的自动重采样；仅更新直接 command 观测槽，不重新计算传感器观测、噪声或延迟历史。“恢复任务采样”在下一个控制步交还原生采样；暂停时立即显示释放状态，采样值可能到下一步才变化。重置测试保留已下发目标。前后端均验证维度、有限数、范围与合法选项。

UI 提供单次下发、归零、恢复任务采样和可选实时下发。慢请求期间只保留最新待发目标，数值输入不能为空。每个命令通过 applied_command_id 和同帧实际值确认；HTTP 202 仅代表接收。没有支持项时明确提示，不提供通用对象路径修改或外力拖拽。

## 分层模块

```text
web/js/views/workbench.js             策略页与页签容器
web/js/features/workbench.js          策略选择、加载、控制与会话卸载
web/js/views/model-library.js         模型库与导入页面
web/js/features/model-library.js      独立模型选择、配置读取与导入
web/js/views/model-detail.js          紧凑参数表格与机体摘要
web/js/features/model-explorer.js      分类、搜索与筛选
web/js/features/task-commands.js       折叠目标、快捷按钮、合并下发与同帧确认
web/js/features/command-presets.js      基于任务字段/范围构建页面快捷目标
web/js/components/model-groups.js      结构浏览分组
web/js/viewer/transport.js            请求、持续帧流与帧身份
web/js/viewer/frame-stream.js          增量二进制解包
web/js/viewer/presenter.js             最新图片解码与 2D canvas 显示
web/js/viewer/input.js                相机输入转发
web/styles/workbench.css              复用既有视觉 token

server/visualization_routes.py        独立传输分派
server/visualization_stream.py        有界最新帧 HTTP 流
server/services/checkpoints.py        记录内 .pt 清单与归属
server/services/models.py             模型库存、详情缓存与兼容选择
server/repositories/models.py        自有模型资源复制和登记
server/services/evaluation_profiles.py 固定测试协议
server/services/visualizations.py     预检、启动与控制校验
server/processes/evaluation_manager.py 自有 worker、预算、IPC 和回收
adapters/model_probe.py               CPU 编译与真实模型参数
adapters/model_tools.py               接口核对与 EntityCfg 构建
adapters/model_revision.py            模型源码/资源缓存签名
workers/evaluation/commands.py        真实任务 command 适配
workers/evaluation/pipeline.py        独立 GL 线程与最新快照调度
workers/evaluation/                  环境、策略、渲染与诊断
contracts/schemas/                   模型、checkpoint、profile、session、control、frame
```

HTTP 进程不导入 Torch/MuJoCo/Warp，不持有环境。CPU 参数读取与 GPU 执行 worker 分离；训练日志 SSE 与可视化会话分离。所有写入在 `--state-dir`，会话文件位于 `evaluations/<session_id>/`，包括冻结权重、模型、配置和 stderr。Warp 缓存在 UI 自有 `runtime-cache/warp`，共享环境只读。

## 接口与生命周期

实际接口和请求以 [API.md](API.md) 及 schemas 为准。持续流目标 30 fps、960×540、JPEG quality 82；仅为显示目标，真实端到端帧率尚未测得。物理 dt 和 decimation 保持任务配置，控制调度以周期开始计时，不额外在计算结束后等待一个 dt。页面显示实际接收 FPS、后端 render/encode/snapshot/step 耗时和仿真实时倍率；渲染不会等待网络。相机请求至多一个在途，其余增量合并，防止慢链路积压。

同时最多一个活动会话。状态为 `starting → paused ↔ running → stopped/failed/finished`。新会话初始暂停；进入页签、读取配置和列出权重不自动启动 GPU。

页面离开或工作区切换只停止本页创建的会话；后台页面暂停，断开 30 秒 lease 到期或超过墙钟预算回收。管理器只使用自有 Popen 句柄，停止失败后只终止这个 worker，不按进程名称搜索或清理他人任务。服务重启不自动恢复 GPU 会话。

模型详情 UI 只读取参数，不接入测试会话。`models/{id}/preview` 保留为独立模型渲染 API，当前详情页不调用；请求该 API 仍会创建渲染 worker，需要明确启动授权。

## 运行验收与待完成项

CPU 验证覆盖全部 .pt 库存、冻结文件、资源复制、模型来源与缓存、源码和 mesh 更新失效、IPC、控制去重、帧身份及自有进程停止。浏览器验证覆盖独立页签与模型选择、真实 27 个 .pt、旧权重选择、未知任务隔离、导入入口、参数来源和窄屏布局。

新增 CPU 验证包含真实任务 command 类的 hold/release、原生起坐渐变、观测/RNG 隔离、快照字段对齐与不共享源张量、慢渲染不阻塞提交和仅保留最新快照。浏览器使用明确标注的 CPU IPC 夹具验证持续帧解码到 canvas、command 下发/确认/释放/实时更新和相机请求；夹具不运行 MuJoCo 或策略推理。

这些检查不能证明真实 GPU 物理与画面一致。获准的一次 GPU 1、有界初始化和最多 1 仿真秒的验证，在冷初始化阶段超时，frame_seq=0；未完成推理、控制步或画面验收。自有会话已停止，未修改训练日志、模型、源码或共享依赖。

后续运行验收须包含：

1. actor/normalizer 与既有 runner 在同一观测和 dtype/device 下输出一致，归一化统计冻结。
2. 相同 task/profile/seed/动作下，带与不带渲染的环境 qpos/qvel/终止一致；相机操作不改变物理状态。
3. 具名刚体/球位姿、随机化字段与渲染快照一致；backlash 和被动关节映射正确。
4. 暂停不增 control_step/sim_time，单步恰好一个控制周期，终止画面不被 reset 替代。
5. 不同 checkpoint 重新初始化，同一协议不受历史训练计数污染。
6. 即时奖励贡献和来源可核对，缺失接触指标不补造；初始化期间其它 HTTP 页面仍可用。

全部验证产物放 `/tmp`。GPU 验证遵守根 AGENTS.md 的明确许可和预算；不得因冷启动慢而自行延长任务。批量 seed 和完整轨迹回看仍未实现。用户明确只要求下发 command，不实现拖拽施力。
