# 实现与验证状态

## 2026-10-11：横向奖励分项与 BAM 页面验证完成

奖励分项移至策略观察窗口下方，使用全宽紧凑多列列表，右侧仅保留同帧诊断；桌面三列、较窄页面两列、手机一列，长列表独立滚动。奖励仍取接受并呈现的同一物理帧，不新增示例或推测数据。

昨天 BAM 驱动详情的浏览器验证已完成：明确选择飞特 XgoDuck 原生模型，核对实际 K_P=5、独立 K_D 未配置，以及供电、PWM、电阻、转矩常数、任务延迟和可展开摩擦参数/来源。修正文案，避免将未加载的辨识 JSON 字段说成实际生效参数。桌面与窄屏布局、折叠展开、无横向溢出和无页面运行错误均通过，修改模块语法检查通过。

验证产物位于 `/tmp/rl-ui-bam-layout-final-20261011/`。奖励布局截图中的数据是明确标记的浏览器临时布局样例，不进入后端或训练记录。浏览器禁用 WebGL 和硬件加速，未启动训练、仿真或 GPU；真实运行帧验证仍待用户授权。

## 2026-10-11：同帧 command 与三轴速度误差

同帧诊断新增实际 command、手动保持/任务采样状态，以及机体坐标系 x/y/yaw 的目标速度、实际速度和有符号误差。可展开本回合 MAE/RMSE，按控制步累计、重置清空，相机和显示帧不会重复计数。command 目标、实际速度和累计统计进入同一不可变物理快照。

真实 SitStand/Velocity command 类的 CPU 张量检查、统计计算/重置、快照独立性与前端诊断内容检查通过。产物位于 `/tmp/rl-ui-frame-tracking-final-cpu-20261011/`。未启动仿真或 GPU；刷新页面并重新加载策略可使用新 worker，正在运行的旧会话不自动替换。

## 2026-10-11：BAM 驱动详情与版本校验同步

驱动与延迟页新增紧凑的 BAM、电机控制器、K_P/K_D、供电、PWM、电流、转矩常数、电阻、惯量和目标限速信息，摩擦辨识参数及配置来源可展开。当前 XgoDuck 的实际固件 K_P 为 5，未配置独立 K_D，电气阻尼由 K_t²/R 推导并单独标注。电机 JSON 参与缓存失效。

修复部署不一致：常驻 Web 服务曾保留更新前的模型版本算法，而新加载进程已包含 JSON，因此误报模型资源变化。重载自己的 Web 服务后，Web 模型详情、全新 CPU 进程和真实策略预检三者版本一致。6 项 CPU 模型检查及真实数据页面内容检查通过，验证输出 `/tmp/rl-ui-model-revision-fix-20261011/`。未启动仿真、渲染或新训练，未修改模型文件或操作现有训练进程。

## 2026-10-10：XgoDuck 原生模型识别修复

移除模型库存中按任务名包含 MicroDuck 的误筛选，改用工作区真实注册任务。飞特 XgoDuck 模型已自动显示；无需重新导入。6 项模型/CPU 通信检查通过，真实模型 CPU 编译核对 15 个关节（含自由基座）、14 个执行器、质量约 0.8 kg、延迟 15–30 ms，原模型文件未改。结果在 `/tmp/rl-ui-xgoduck-model-20261010/result.json`。已重载本项目预览服务，未启动仿真、渲染或新训练，现有外部训练未操作。

## 2026-10-10：训练总览、当前配置与直接训练

队列嵌入训练总览，点击任务查看对应记录的保存参数与实时指标，不使用默认值填实测。下一次实验自动沿用同任务正在训练/当前查看记录的已保存参数，缺项使用当前源码；用户只改需要改变的值，提交时未改值也保留。当前配置作为差异标识基线，草稿保存该基线，避免载入后需要重填。

新增真实训练启动参数、GPU 选择、开始按钮、同 GPU FIFO 队列、日志与自有任务取消/停止。使用独立原生 mjlab worker；不会因为进入页面启动训练，关闭 UI 保留已启动任务。当前飞特训练通过明确 PID/启动元数据关联，只读显示，不接管。

页面已加留白，只展示常用和更多训练参数，去掉千余项原始字段清单。速度误差卡片改为平均存活时长：从记录的平均回合长度乘实际物理 timestep × decimation，缺少时间步时保留控制步数，不猜存活率。

28 项 CPU 回归、全部前端模块语法、训练页面 CPU 替身流程、原有摘要/草稿/历史/窄屏检查、当前配置与时长换算检查通过。飞特真实注册任务的 --prepare-only 验证通过，确认参数覆盖及完整配置序列化，未创建环境。没有启动新真实训练、仿真或 GPU 渲染；已存在训练继续运行。

验证输出：`/tmp/rl-ui-training-baseline-cpu/`、`/tmp/rl-ui-training-baseline-browser/`、`/tmp/rl-ui-training-native-prepare-final/`、`/tmp/rl-ui-training-current-base-original-pages/`、`/tmp/rl-ui-training-live-readonly/`。实际飞特页面只读验证确认 4096 个并行环境、GPU 1 自动带入且显示默认，未点击开始训练。预览服务启用 --enable-training，地址仍为 http://127.0.0.1:5180/，状态目录沿用 /tmp/rl-ui-preview.HPdamz/state。详见 TRAINING.md。

## 此前状态：2026-10-10

策略页布局调整：任务与模型、策略/PT 选择位于观察窗口上方；右侧仅保留同帧诊断和奖励。command、测试机体摘要、测试条件及动作状态位于窗口下方的全宽横向面板。command 默认常显快捷按钮，具体目标、实际数值和快捷速度可收起/展开；速度任务一键前进、后退、横移、转弯、停止移动，坐站任务一键站立/坐下。页面预设按实际注册字段与范围构建，不代表训练参数或日志；点击直接下发并等待同帧确认。只读页面检查（含 27 个 PT）、CPU IPC 联调、真实任务描述的快捷值/坐站标志/窄屏布局检查均通过，未启动 GPU。产物位于 `/tmp/rl-ui-shortcuts-readonly-20261010/`、`/tmp/rl-ui-shortcuts-commands-20261010/` 和 `/tmp/rl-ui-shortcuts-layout-20261010/`。

模型详情已改成紧凑的分类列表：模型选择与导入同一行，概览合并一行，关节按部位分组，保留搜索和驱动/被动筛选。关节和执行器均使用共享表头，不为每项创建卡片；详细字段及完整配置按需展开。模型详情继续独立于策略选择、测试诊断与奖励。

策略页新增实际任务 command 输入：移动目标、起坐和注册位姿，范围/维度来自真实 command term。支持下发、归零、恢复任务采样和实时更新；同帧实际值与 applied_command_id 确认，HTTP 202 仅代表接收。起坐保留任务原生渐变；命令更新只改直接 command 观测槽，保留传感器噪声和历史。

画面改为一个持续 HTTP 二进制流，图片和同帧诊断一起发布。物理线程生成独立只读快照，渲染线程独占 GL，慢显示只丢旧快照/旧图片；相机与 command 请求有界合并。修复计算结束后再等待一个 dt 的调度、非 HTTPS 下 command ID 生成，以及重置后迟到旧渲染帧回退 generation 的问题。30 FPS 为显示目标，不是实测结果。

本轮验证：

- 24 项 CPU 检查通过，包括慢渲染提交不阻塞、最新快照保留、相机复用同一物理状态、旧代次渲染帧隔离、持续帧流和进程回收。
- 实际 SitStand/Velocity command 类在 CPU 张量上验证 hold/release、原生起坐渐变、注册范围和观测/RNG 隔离；快照验证字段对齐、与源张量独立且不可写。未创建仿真环境或 GL。
- 28 个前端模块语法及 Node 状态检查通过；持续帧分块解码、JPEG MIME、过期解码隔离、相机队列和普通 HTTP command ID 验证通过。
- 真实 CZQ 模型/记录的只读浏览器验证通过：分类表格、筛选、27 个保存 PT、独立页签/模型选择、导入入口、未知归属隔离和窄屏布局，零页面运行错误。
- 独立 CPU IPC 浏览器夹具验证 command 下发/同帧确认、释放、实时最新目标、归零、相机请求、单步、停止和 canvas 解码。夹具不代表真实策略或物理验收。
- 原有决策页完整浏览器流程通过：实时摘要、超参/奖励差异、草稿、历史、任务切换和窄屏。

用户本轮明确选择“暂不运行 GPU，只完成 CPU 和页面验证”。没有启动 GPU；新版真实策略效果、端到端帧率和物理一致性保留为待验收。此前一次冷初始化未取得首帧的结果不能作为新版通过依据。

预览：`http://127.0.0.1:5180/`，状态目录 `/tmp/rl-ui-preview.HPdamz/state`。此前暂停时已关闭自有预览与测试浏览器，本轮已重新启动；不会自动启动仿真。全部验证产物在 /tmp：

- `/tmp/rl-ui-compact-final-cpu-20261010/cpu-result.json`
- `/tmp/rl-ui-command-final-cpu-20261010/command-cpu-result.json`
- `/tmp/rl-ui-compact-final-browser-20261010/`：真实模型页面截图与 browser-result.json
- `/tmp/rl-ui-command-final-browser-20261010/browser-command-result.json`：明确标记的 CPU 交互夹具
- `/tmp/rl-ui-compact-original-ui-20261010/browser-result.json`

参考项目、共享环境、权威仓库、个人训练源码和原始日志/模型均未修改。以下保留此前实现与验收记录。

2026-10-09，独立项目位于 `/home/renatus/rl-training-ui`，前端位于 `web/`。参考项目 `/home/renatus/web` 未修改，基础 CSS 与字体只读复制后在本项目复用。

## 已实现

工作区添加/编辑/移除/切换、日志自动发现与手动登记/移除/恢复、旧记录任务归属补充、真实注册表探测接口、带记录次数的任务选择、统一风格的下拉组件、超参数与奖励编辑、默认/待保存/已保存标识、逐项恢复、配置差异、实验备注、草稿保存/载入/导出、训练记录、SSE 实时摘要、TensorBoard 地址配置与入口。

前端拆为 API、状态、组件、视图与事件协调；后端拆为传输路由、业务服务、状态仓储和只读适配器。共享契约和架构说明见 `contracts/` 与 `docs/`。源码已利用本机已有工具分行整理，没有安装依赖。

## 决策页验证

- 原有 18 项 CPU 验证通过；当前合计 23 项，新增 3D 项见下方：原有契约与实时摘要测试，以及配置缓存恢复/源码变化失效、慢日志与 SSE 的并发隔离、目录自动识别/去重、记录移除持久化/恢复、旧日志归属只写 UI、工作区编辑/移除/重新登记、草稿删除、规范 manifest/配置快照、UUID 副本去重与移动、后端依赖边界。
- 当前 23 个 ES module 通过现有 Node 的语法检查。Node 状态验证通过：默认基线、保存基线、逐项恢复、无效输入状态与任务精确计数。
- Firefox 157 软件渲染联调通过：初始呈现、字体、实时更新、暂停/恢复显示、参数/奖励差异、草稿保存/载入、历史记录、任务切换、工作区弹窗、窄屏布局与运行错误检查。
- 第二组独立 CPU 样例浏览器联调通过：自动识别、手动登记、任务归属、计数变化、移除后重新扫描/恢复、编辑日志根目录、草稿删除、工作区增删、原文件字节保留、无页面运行错误。样例注入目录/指标接口，不冒充真实注册表或训练验证。
- 参数徽标与恢复操作的浏览器联调通过：默认、已改待保存、已改已保存、恢复默认后待保存、重新输入已保存值、奖励恢复保留超参。
- 下拉专门联调通过：真实鼠标操作、方向键/Home/End/Enter/Space、Esc 焦点返回、外部点击、动态次数同步、禁用状态、切换后的菜单释放、窄屏定位与无页面错误。弹窗内的下拉选择也验证通过。
- 桌面与窄屏截图已保存。Firefox 此会话的窄屏实际 viewport 是 500 px；未把窗口申请的 390 px 当成已验证尺寸。
- TensorBoard 适配器分别用旧格式与规范 manifest 的 5 个临时 CPU 事件验证成功。两者 reward=4.5、原始 step=4；旧格式的本次完成轮数保持 null，明确 start_index=0 的规范格式正确显示完成 5 轮。

所有测试状态、日志、临时事件和截图均位于 `/tmp`，未在源码工作区生成测试日志。早期决策页验证没有启动 GPU；本轮经授权尝试了有界 3D 冷初始化，详见下方。未启动训练，未修改共享 Python 环境。

## 当前限制

预览同时保留明确标注的样例工作区和用户登记的 czq。已在 /home/renatus/microduck-sim-clean-czq 只读验证真实注册表、默认配置和原始 TensorBoard 事件。九条旧记录均未记录 task_id，任务页不会自动选用；可在实验记录打开独立摘要并核对归属。真实摘要缓存周期为 5 秒，另受原 writer 写盘时间影响。

TensorBoard 入口需要用户配置已有服务地址，不自动启动它。此段记录此前限制：当时 Web 仅导出待审阅配置。当前版本已提供新训练、队列及自有任务停止，见本文顶部与 TRAINING.md；续训尚未接入。

没有来源的运行状态、任务 ID、当前奖励权重和续训起点显示未知，不猜测。未归属记录不计入任意注册任务，不出现在任务页下拉中；独立摘要只显示原始日志，禁止搭配默认配置。样例奖励、阶段、行为指标与 checkpoint 名称不代表真实实验结果。

## 当前预览

服务：`http://127.0.0.1:5180/`，远程 VS Code 需转发 5180 端口。

本次预览状态：`/tmp/rl-ui-preview.HPdamz/state`。

截图与浏览器验证：`/tmp/rl-ui-preview.HPdamz/review-v2/desktop.png`、`mobile.png`、`parameter-markers.png`、`record-management.png`、`workspace-management.png`、`browser-result.json`、`management-result.json`。

最终 CPU 验证：`/tmp/rl-ui-check-v2-final-rcb2eahp`。TensorBoard 规范验证：`/tmp/rl-ui-tb-standard-dobjee_w`。


## 后续接入

日志标准与元数据写入钩子已提供，见 LOG_FORMAT.md 与 integration/run_manifest.py；尚未改动或接入现有训练启动器。3D 工作台与独立执行 worker 已实现，完整说明见 3D_INTEGRATION.md。真实策略推理、画面和物理一致性仍待运行验收；不要求恢复历史训练。


最新下拉截图与验证：`/tmp/rl-ui-preview.HPdamz/review-v3/dropdowns-final/task-dropdown.png`、`workspace-dropdown.png`、`mobile-dropdown.png`、`select-result.json`。弹窗下拉：`review-v3/dialog-dropdown.png`。完整 UI 流程使用独立的新建样例服务，结果在 `review-v3/positive-workflow/`，不会依赖已完成的旧样例或修改用户的预览登记。

## 数据来源与慢加载修复验证

来源依据见 DATA_SOURCES.md。截图的 reward=119.5859146118164、learning_rate=0.0002562890585977584、fps=21293 来自原始日志 step=9548；最后指标时间为 2026-09-15 21:00:26 UTC。没有将这些起坐目录下的未知 task_id 记录归入踢球任务。

通过常驻 CPU 读取进程与增量 Reload，实际日志缓存过期后的读取约 0.048 秒；框架首次导入仍约十几秒。配置已持久缓存并按源码/依赖签名自动失效，Web 重启后实际目录 0.052 秒、任务配置 0.015–0.023 秒、记录列表 0.011 秒。耗时仅为此服务器本次实测，不保证其它工作区相同。

慢源浏览器验证通过：配置等待期间导航、配置先于指标显示、日志等待期间编辑、未归属独立摘要、任务下拉精确匹配、迟到响应不覆盖页面、缺测不补造、无记录任务没有指标。两个临时 CPU 事件追加验证通过：复用同一 worker，新增事件即时可见、task_id 和配置缺失保持未知。

当前验证产物：/tmp/rl-ui-source-performance-check-final，包括 actual-provenance-performance.json、restart-cache-performance.json、cpu-result.json、incremental/、slow-browser/、workflow/、management-final/、select-final/ 和 actual-browser/。本次服务沿用原来的 /tmp/rl-ui-preview.HPdamz/state；未修改个人训练源码、日志、模型、共享依赖或训练进程。

实际工作区浏览器只读联调已通过：九条未知归属记录隔离、无日志任务没有实测值、独立日志摘要、原始 tag/日期/数值核对、慢日志期间导航、返回任务后无数据混入。最终截图在 actual-browser/actual-task-with-no-linked-log.png 与 actual-unclassified-log-summary.png。


## 3D 工作台与模型详情拆分（本轮）

独立导航“3D 工作台”包含策略测试和模型详情。策略测试可直接选策略、记录与所有保存的 .pt；历史记录可跳转。模型详情拥有独立模型选择和导入入口，主要展示关节限位、执行器、延迟、功率缺项及配置来源，不共用策略选择、测试条件、同帧诊断或奖励卡片。详情改选模型不覆盖策略测试的模型和 .pt。

后端补齐 checkpoint、model、profile、会话与控制服务、独立 GPU worker、IPC 帧和原生渲染适配；HTTP 主进程不导入框架。模型详情使用 CPU 编译，不创建环境或渲染。七份 3D JSON schema 已提供，目录资源、模型复制及会话产物只写 UI state-dir。

本轮验证：

- 23 项 CPU 检查通过：保留原 18 项，新增全部 PT 库存与冻结、引用资源复制、模型来源/缓存、XML/mesh 更新失效、自有 IPC/control 去重/同帧 HTTP/停止回收；公开 payload 通过契约检查。
- 23 个前端模块语法与现有 Node 参数状态检查通过。
- 原有决策页完整浏览器流程在独立 CPU 样例服务通过：实时摘要、草稿、参数徽标、记录、任务切换与窄屏。产物位于 /tmp/rl-ui-3d-separated-original-ui-20261009。
- Firefox 真实 CZQ 工作区联调通过：独立导航/页签、详情无测试控件、改选详情模型不覆盖策略模型、27 个保存 PT 和旧 PT 选择、未知记录显式选择任务、导入入口、真实参数及窄屏无横向溢出，零页面运行错误。该验证未启动 GPU。
- 原生及已导入 SitStand 模型 HTTP 契约通过；compiled SHA 一致，delay 为 15–30 ms，缺失总功率为 null。未知历史任务归属保持不变。

GPU 验证限制：用户授权一次 GPU 1、单环境、最多 1 仿真秒、总耗时不超过 3 分钟的检查。冷初始化未在该次时限内完成，frame_seq=0，未取得推理结果或图像；自有会话已停止。不能据此宣称实际策略效果、渲染或物理一致性通过验收，后续需继续完成运行检查。

当前预览仍为 http://127.0.0.1:5180/，状态目录 /tmp/rl-ui-preview.HPdamz/state。最新产物：

- /tmp/rl-ui-3d-separated-final-cpu-20261009/cpu-result.json
- /tmp/rl-ui-3d-separated-final-browser-20261009/browser-result.json
- 同目录 model-detail.png、model-import.png、policy-selection.png、narrow.png
- /tmp/rl-ui-3d-separated-actual-20261009/contracts-result.json

全部检查状态与截图在 /tmp。没有改动参考站、个人训练源码、原始日志/模型或共享依赖。
