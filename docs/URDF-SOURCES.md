# Microduck 已成型 URDF 资源核查

更新时间：2026-10-10

## 结论

已经有可直接使用的成型模型，不需要从零自己测量并重建整机 URDF。

推荐优先级：

1. `osrbot/microduck-ros2-isaac` 的 `microduck.urdf.xacro`：最完整、来源最清晰，适合 ROS 2、RViz、KDL、碰撞检查和运动学。
2. `zhuoligetu123/microduck-hd1910m` 的 `robot_description/microduck.urdf`：最贴近 HD-1910 实机项目，附带舵机编号和零位/HOME 说明，适合参考飞特部署映射。
3. `AI-FanGe/Microduck-build-tutorial` 的旧版 `robot.urdf`：可以查看，但不建议作为当前项目的主模型。

官方 Pollen 仓库和当前 `microduck-replica` 主仓的主要格式是 MJCF，不是 URDF。它们已经包含运动学树，因此不能因为文件后缀不同就认为没有现成模型。

## 资源一：ROS 2 Xacro，主推荐

仓库：

<https://github.com/osrbot/microduck-ros2-isaac>

文件：

<https://github.com/osrbot/microduck-ros2-isaac/blob/main/ros2_ws/src/microduck_description/urdf/microduck.urdf.xacro>

README 明确说明它：

- 由固定版本的 Pollen `microduck_rl` MJCF 生成；
- 保留 15 个物理 link 和 14 个可动关节；
- 保留关节轴、行程范围、完整惯量张量；
- 包含 visual mesh 和 collision mesh；
- 14 个可动关节与 14 维策略动作接口一致；
- 提供 RViz 交互滑块和 HOME 姿态查看；
- 不包含实体机器人驱动，也不宣称已经通过真实硬件 `ros2_control` 验证。

安装后可以生成普通 URDF：

```bash
ros2 run xacro xacro \
  ros2_ws/src/microduck_description/urdf/microduck.urdf.xacro \
  > microduck.urdf
```

这份模型适合作为你们团队的“公共几何/运动学基线”。不要因为使用 Xacro 就手工重写全部 link、joint、惯量和轴向。

## 资源二：HD-1910 实机项目 URDF

仓库：

<https://github.com/zhuoligetu123/microduck-hd1910m>

文件：

<https://github.com/zhuoligetu123/microduck-hd1910m/blob/main/robot_description/microduck.urdf>

舵机编号：

<https://github.com/zhuoligetu123/microduck-hd1910m/blob/main/robot_description/servo_ids.json>

这个项目的 README 还明确写了：

- 使用 Radxa Zero 3W + 飞特 HD1910M；
- 舵机编号与关节名称的对应关系；
- `q = direction × (ticks − zero_ticks) × 2π/4096` 的硬件映射形式；
- “URDF 零位”和“HOME 站姿”不是同一个概念；
- HOME 是策略默认姿态，不能把 HOME 直接写成舵机硬件零位。

它是说服同伴最有力的实例：已经有人在 HD-1910 实机路线中使用现成 URDF 和独立安装标定文件，而不是重新测量整机运动学。

### 使用时的限制

这份 URDF 的视觉网格仍包含 `xl330.stl`、`np_f970.stl`、Raspberry Pi Zero 2W 等原版/旧版硬件表示。它的关节树和部署映射有参考价值，但不能直接当作你们飞特 v2.1 打印件和 Radxa 2G 的最终外观/碰撞模型。

你们应当：

- 复用关节名称、拓扑、轴向和限位；
- 复用其 ID/关节映射思路，但改成你们已经冻结的 ID 表；
- 把 `xl330.stl` 等旧视觉件替换为飞特版 CAD 网格（如果需要高保真显示）；
- 把本机独立 IMU 作为固定 link 或单独传感器配置加入，而不是把它当成 URDF 的动力学关节。

## 资源三：旧版 Onshape 导出 URDF

仓库：

<https://github.com/AI-FanGe/Microduck-build-tutorial>

文件：

<https://github.com/AI-FanGe/Microduck-build-tutorial/blob/master/microduck/src/model/urdf/robot.urdf>

它可以作为历史参考，但模型命名、结构和质量分组与当前官方 MJCF/RViz Xacro 不完全一致。不要同时混用它的 joint 名称和当前 `microduck-replica/software/training/` 的 14 维动作顺序。

## 当前项目应该怎么用

### 用于运动学、可视化和装配检查

采用 `osrbot` 的 Xacro 作为主模型，保留：

- link/joint 拓扑；
- joint origin；
- joint axis；
- joint range；
- link mass/inertia；
- visual/collision mesh 关系。

### 用于飞特实机控制

不要把 URDF 当成舵机配置文件。单独维护：

```text
servo_ids.json
directions.json
zero_offsets.json
joint_limits.json
imu_calibration.json
```

URDF 给出的是“理想模型坐标 q”。实际舵机读数通过下面的映射进入模型：

```text
q = direction × (ticks - zero_ticks) × 2π / 4096
```

因此只需要实测/标定：

- 每颗舵机 ID；
- 正负方向；
- 零位偏移；
- 真实机械安全限位；
- 独立 IMU 的偏置、轴向和安装旋转。

不需要重新标定：

- 每个 link 的名称；
- 关节父子关系；
- 关节轴大方向；
- CAD/MJCF 已给出的关节中心和连杆长度；
- 已有的质量和惯量初值。

### 用于强化学习

训练工程继续以 MJCF 为主，不把 URDF 替换成训练输入。当前 `software/training/` 已经使用 MJCF、BAM 执行器模型和 HD1910 M6 参数。URDF 主要用于 ROS/可视化/运动学工具链。

## 给同伴的简短论证

可以直接这样说：

> 我们不是没有模型，而是已有官方 MJCF 和社区生成的完整 URDF/Xacro。模型里已经有运动学树、关节轴、限位、质量、惯量和碰撞网格。重新测量这些内容会重复劳动，还可能破坏与官方 14 维策略接口的一致性。我们真正需要自己标定的是硬件个体差异：舵机 ID、方向、零位、实际安全行程、IMU 偏置和安装姿态。先复用模型，再对这些硬件参数做验证和覆盖，才是可复现、可维护的工程流程。

## 许可和版本注意

这些 URDF/Xacro 的几何网格源自 Pollen Microduck 模型。使用、复制或重新发布时必须保留上游署名和对应许可证说明。建议把外部仓库 commit 固定下来，不要直接追踪其最新 main 分支。
