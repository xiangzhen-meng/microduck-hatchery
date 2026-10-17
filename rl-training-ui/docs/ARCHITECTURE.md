# 架构与开发边界

浏览器 views/components → api.js → HTTP routes → services → repositories / read-only adapters。

HTTP 层只管理请求、响应、同源校验和 SSE；业务层处理工作区归属、任务配置、草稿和实验摘要；仓储层只写 UI 自有状态；适配器子进程只读用户明确选择的源码和日志。禁止在 HTTP handler 中导入 torch 或创建仿真环境。

每个请求携带 workspace ID，训练记录和草稿在服务端校验归属。任务目录探测按工作区启动独立进程，避免 Python 模块缓存串用。工作区切换取消全部旧请求；任务配置、日志摘要分别使用请求取消范围和选择版本，页面另有渲染版本。配置返回不等待日志摘要，迟到响应不会覆盖已经切换的任务或页面。

扩展页面放在 `web/js/views`，复用 `components`；新增数据源通过 `adapters` 接入，由 services 规范化为共享契约。新增可编辑字段需同时更新字段元数据、后端校验、契约 fixture 和 CPU 测试。基础样式来自参考项目的只读复制，训练台扩展独立维护。

业务状态通过 JSON 元数据原子持久化；写入根目录由启动参数指定。测试使用自己创建的 `/tmp` 目录，不在源码工作区产生日志或缓存。


## 可检查的开发规则

路由只调用组合根注入的 service，不导入具体 services/adapters。services 只处理业务规则与缓存，文件扫描/框架读取放 adapters，写入放 repositories。repositories 不依赖 services 或 adapters。server 主进程所有模块禁止导入 torch、mujoco、warp、mjlab 或个人训练包；相关读取由独立只读 probe 完成。CPU 验证包含 AST 依赖边界检查。

工作区编辑/移除、记录登记/移除/恢复分别归 WorkspaceService、RunService；记录扫描独立在 adapters/log_discovery.py。前端管理动作在 features/management.js，参数状态比较在 state.js，徽标在 components/changes.js。后续新页面或 3D 不应把目录扫描、进程操作或模型逻辑塞进 app.js/routing.py。

HTTP 服务写入范围为 --state-dir 的 UI 元数据、导入资源与自有会话。提交训练后，独立 worker 在个人工作区创建新日志目录，不覆盖原记录。integration/run_manifest.py 只由独立启动器/worker 调用，不被 server 模块导入。规范见 LOG_FORMAT.md；3D 策略测试、原生后端渲染与独立 worker 边界见 3D_INTEGRATION.md；图像及诊断来自同帧环境状态，测试数据不合并进训练记录。

参数修改以任务默认配置为比较基线，保存状态以最近保存/加载的草稿为基线，二者分别显示。实际训练动态学习率与课程权重只作为观测，不能自动触发“已修改”标识。逐项恢复以及奖励整体恢复都不修改当前训练；奖励恢复不会清空其它超参。


统一下拉组件在 web/js/components/select.js，独立样式在 web/styles/select.css，复用既有颜色和字体变量。保留原 select 作为表单值与 change 协议载体，组件负责外观、选项说明、键盘、弹层定位和 DOM 清理；任务计数仍来自业务状态，后端协议无需为样式变更增加分支。

## 数据来源与读取性能

任务页使用 task_id 完全一致的有效记录，未知归属只在实验记录和独立只读摘要展示。components/provenance.js 统一校验 workspace/run/task 三个 ID、指标质量和来源提示；views/run-detail.js 不依赖任务默认配置，不提供参数编辑。没有匹配日志时显示缺失状态，禁止用默认值或样例补齐实测指标。

adapters/runtime.py 管理最多 8 个自有 CPU 只读进程；read_worker.py 只允许 catalog_probe/log_probe/model_probe 三种适配器。每个源码路径和适配器类型独立，常驻复用导入；配置源码变化或显式刷新重启对应配置读取进程。退出只回收本服务创建的读取进程，不触碰训练进程。

log_probe 每个读取进程最多保留 4 个 EventAccumulator，复用 Reload 增量读取，避免每 5 秒重新扫描全部事件。目录发现、单条日志摘要、单条 SSE 回放分别加锁，慢日志不阻塞目录列表和其它记录。

CatalogService 的持久缓存写入 --state-dir/catalog_cache.json，经 StateRepository 原子更新。adapters/source_revision.py 根据所选 src/*.py、pyproject、适配器与共享依赖版本的文件签名失效；源码变动自动重新读取，第一次无缓存仍有框架导入时间。缓存不写入源码和日志目录。


## 3D 页面与执行边界

3D 工作台是独立导航。features/workbench.js 管理策略测试，features/model-library.js 管理模型详情，分别持有选择版本、请求与页面状态。模型详情只显示模型与配置，不挂载策略诊断或运行控件；其模型选择不会覆盖测试模型。共享模型库存与参数组件不代表共享页面职责。

visualization_routes.py 仅分派注入的服务。ModelService 经 CPU model_probe 编译参数与缓存，ModelRepository 复制引用资源到 UI 状态目录。参数读取不创建环境、GL 或 GPU 任务。model_revision 同时跟踪任务 Python 与 XML/mesh/texture 文件签名。

VisualizationService 处理模型/任务/记录归属、协议和控制校验，EvaluationManager 单独管理自有 worker、冻结 checkpoint、IPC、lease、预算与回收。worker/evaluation 内部执行真实环境、推理与渲染；HTTP 和训练日志读取进程均不持有仿真对象。固定协议、来源、模型/权重 SHA 和同帧身份在接口中明确保留。

页面或工作区离开停止自有会话，隐藏页面暂停策略；模型详情不会启动渲染或仿真。会话最多一个，16 帧缓冲，32 个内存会话摘要，stderr 有界，Warp 缓存放 UI 自有目录。服务退出只回收本服务创建的进程。

持续帧传输由 server/visualization_stream.py 管理，状态/图片/诊断通过一个连接发布。features/task-commands.js 只组织输入与确认；workers/evaluation/commands.py 是显式任务适配，不提供通用属性写入。model-explorer.js 和 model-groups.js 只负责分类筛选，不推断物理限制或任务归属。

物理线程独占真实环境与策略；它打包实际随机化模型/状态到不可写 CPU 快照。pipeline.py 中独立线程独占 GL 和渲染副本，只保留一个最新待渲染快照。渲染副本的 mj_forward 不回写真实环境；HTTP 网络不参与控制周期。前端 presenter.js 只有 2D 图片解码和显示，帧、command 和相机均保留状态代次及确认 ID。


## 训练控制

队列嵌入总览，没有独立导航。views/training.js 生成表单与队列，features/training.js 管理提交、幂等、轮询与选择，record-parameters.js 只从所选记录提取参数。下一次实验以同任务当前训练/查看记录保存参数为初始值，缺项才用当前源码；提交时保留全部未改值。

training_routes.py 只分派服务；TrainingService 复用草稿字段白名单，校验工作区/GPU/版本；TrainingManager 管理持久队列和进程身份。只有开启 --enable-training 后的显式 POST jobs 创建任务。GET、草稿保存、页面打开均不启动训练。

workers/training/main.py 经唯一 mjlab.sh 导入当前工作区，应用覆盖、冻结真实配置和 manifest，再调用原生 run_train/注册 runner。GPU 物理编号映射为 UUID / cuda:0，同一 GPU 的 Web 任务 FIFO。日志回调只观测进度和实际 reward_manager 的权重，保留原生训练算法与物理。

停止校验当前用户、PID、起始 ticks 和唯一 request 路径。服务退出只停调度，保留训练；重启恢复身份，不重复启动不确定任务。外部进程只读识别；无法确认日志时保持未知，人工关联只写 UI。依赖异常只报告，不修复公共环境。
