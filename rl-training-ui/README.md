# MicroDuck RL Studio

一个独立的强化学习实验决策界面，前端在 `web/`。复用参考项目的基础样式，未修改 `/home/renatus/web`。

## 直接运行

基础 UI 和样例实时服务仅使用 Python 标准库，无需安装任何依赖：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 /home/renatus/rl-training-ui/server/app.py --mode fixture --port 5180
```

通过 VS Code Ports 转发 5180，浏览器打开 `http://127.0.0.1:5180/`。

- `fixture`：明确标记的演示任务、配置、实验与实时摘要，每 2 秒更新。
- `readonly`：启动空界面，在页面添加自己的服务器源码目录、已有日志根目录与 TensorBoard 地址。
- `--enable-training`：开启按钮启动能力，默认关闭，只对真实个人工作区生效。
- `--state-dir`：指定 UI 元数据目录，默认 `rl-training-ui/state`。冒烟和浏览器验证一律指定新建 `/tmp` 目录。

工作区选择不启动或停止训练。草稿保存在 UI 数据目录，不修改任务源码；配置可以导出为 JSON。「下一次实验」支持设置参数和 GPU，点击开始训练后进入总览内的队列。实际任务目录与日志读取经 `/home/renatus/mjlab/mjlab.sh`，依赖缺失直接报告，不安装或同步共享环境。

启用训练按钮的启动方式：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 /home/renatus/rl-training-ui/server/app.py --mode readonly --port 5180 --enable-training
```

队列位于训练总览，点击查看对应记录；总览不以任务默认值补齐。下一次实验自动带入同任务当前训练/查看记录的已保存参数，缺项使用当前源码值。关闭页面或服务保留已经启动的训练，停止按钮只作用于 Web 创建的任务。执行边界见 [TRAINING.md](docs/TRAINING.md)。

新训练自动后台启动独立的 CPU TensorBoard，身份与端口写入运行目录 `tensorboard.json`。选择对应记录后点击 TensorBoard，经当前 Web 服务同源代理打开，只需要转发 Web 端口。训练进程退出后自动释放本轮 TensorBoard 端口；旧记录或手动启动的服务仍支持工作区地址。独立脚本接入调用 `integration.tensorboard_service.start_tensorboard(repo, run_dir, run_id, training_pid)`，它仅附加指标服务，不启动训练。用户操作见 [TensorBoard 操作指南](/home/renatus/microduck-sim-feetch-czq/docs/TensorBoard操作指南.md)。

## 已实现

工作区注册/编辑/移除和切换、日志自动发现与手动登记/移除/恢复、任务记录次数、统一下拉样式与键盘选择、逐项超参修改与保存状态标识、真实任务配置的只读探测、常用超参与奖励权重/标量参数编辑、配置差异、实验备注、草稿保存/载入/导出、实时摘要、历史记录、TensorBoard 访问入口和响应式布局。

真实日志读取使用已有 TensorBoard 事件，当前缓存周期为 5 秒；总延迟还包含原 writer 写盘时间。没有可靠记录的本次完成轮数、任务 ID、运行状态和当前奖励权重保持未知。默认配置与实际日志值分别标注。任务页仅使用 task_id 完全匹配的日志；未归属记录在实验记录中打开独立只读摘要。数据来源见 [DATA_SOURCES.md](docs/DATA_SOURCES.md)。

样例仅演示 UI。Velocity 部分静态参数来自已核对的源码；其余样例奖励、指标、阶段和 checkpoint 不代表真实训练结果。

## 分层

- `web/js/views/`：页面组合，`components/`：表单、图表、图标和 DOM 工具。
- `web/js/state.js`：页面状态与选择版本；`api.js`：HTTP 协议；`app.js`：用户事件和订阅协调。
- `web/styles/foundation.css`：从参考项目提取的基础 CSS；`studio.css`：训练台布局与组件扩展。
- `server/routing.py`：传输与路由，`services/`：业务规则，`repositories/`：UI 元数据持久化。
- `adapters/`：个人源码注册表与 TensorBoard 的只读边界；Web 主进程不导入训练框架。
- `contracts/schemas/`：数据约定，`docs/`：架构与接口文档，`tests/`：CPU 验证。

完整后续范围见 [执行计划](docs/PLAN.md)。Web 已提供独立的新训练启动与队列，不自动续训；3D 策略测试已实现独立 worker 和交互接口，真实 GPU 画面与物理一致性尚待运行验收。进入页面不会自动启动 GPU。

实现与验证范围见 [状态记录](docs/STATUS.md)。CPU 验证使用 `tools/validate_cpu.py --output-dir <新建的 /tmp 目录>`，需设置 `PYTHONDONTWRITEBYTECODE=1`。


日志规范与可接入的元数据钩子见 [LOG_FORMAT.md](docs/LOG_FORMAT.md)；3D 工作台实现与验收见 [3D_INTEGRATION.md](docs/3D_INTEGRATION.md)。Web 删除只移除登记，保留源码、日志和模型。


统一下拉组件在 `web/js/components/select.js` 与 `web/styles/select.css`，工作区、任务、记录及表单共用。浏览器正向联调可使用 `tools/browser_check.py --isolated-fixture`，管理联调和下拉联调分别为 `tools/browser_management_check.py`、`tools/browser_select_check.py`，均要求已有 WebDriver 会话和工作区之外的输出目录。

配置使用随源码变化失效的 UI 持久缓存，首次导入以外的任务切换复用读取进程；日志增量读取。配置显示不等待指标读取，慢请求期间导航和编辑可用。慢数据源专门验证见 tools/browser_loading_check.py，新增事件读取验证见 tools/reader_incremental_check.py，均使用 /tmp CPU 数据。


## 3D 工作台

“策略测试”和“模型详情”分别使用独立页面与选择状态。模型详情提供模型导入、分类紧凑列表、搜索筛选、关节与执行器限制、真实配置和来源；不需要策略、记录或 .pt，也不显示测试诊断。导入入口读取服务器 MJCF/XML 与引用资源，复制到 UI 模型库，不修改原文件。

策略测试先选测试任务和对应模型，再选择策略、实验记录与该记录里任意已保存的 .pt。已归属记录严格匹配；未知归属单列并要求显式测试任务。权重只有点击“加载策略”后才在独立 worker 加载，初始暂停；运行、单步、重置、相机操作和任务 command 都由后端执行。画面与诊断通过持续帧流发送，物理与渲染线程分离。手动目标只作用于本次测试，范围与维度来自实际任务。

GPU 设备用 `--evaluation-device cuda:1` 指定，默认 cuda:0。参数详情仅 CPU 编译；启动策略或独立渲染需遵守服务器明确授权。会话产物在 --state-dir/evaluations，测试输出指定 /tmp。2026-10-10 的紧凑布局、command 和持续帧流已通过 CPU/页面联调。用户本轮暂不运行 GPU，新版实际帧率与物理一致性仍待验收。此前冷初始化检查没有取得首帧，不作为新版运行通过证据。完整边界和待验收项见 [3D_INTEGRATION.md](docs/3D_INTEGRATION.md)。
