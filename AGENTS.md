# RidgeRide 全局协作协议

视觉以真实世界为参照。山体尺度、地貌、植被、道路、人物比例、装备材质、光影和动作都经得起近看。高速与左右分屏时看清坡度、路面、障碍和落点，能预判物理反馈。操控优先爽快、及时、可信。起跳、碰撞、失衡和恢复可追溯到输入与接触。

## 分层阅读

- L0　全项目只维护这一份 AGENTS.md。先读本协议和[项目现状](Docs/项目现状.md)。用户决定优先级。
- L1　指定目标直接读 Docs/Roadmap/Pxx_*/Gyy_*/plan.md，确认必读、范围、禁区和完成条件。只有规划时才看[阶段路线](Docs/Roadmap/阶段路线.md)和相关里程碑。临时修复从复现条件进入。
- L2　按下表和计划选取涉及的生效规范与测试标准。跨域取并集，范围变化或上下文压缩后重核。运行 `./Scripts/Validation/Test-ProjectRules.ps1 -Goal P07-G03 -Target Source/RidgeRide/UI/HUD/RidgeHUD.cpp` 可列出入口，无编号时省略 -Goal。
- L3　查相关源码、配置和用例，按任务调用技能。只查相关小节，不递归展开链接。设计表达意图，实测只证明对应版本。草案、原型和参考资料不授权开工。
- L4　只在追查故障或决策时查 Git、交接与 Saved/Reports。旧参数和计划不能代替当前实现。

## 按任务选读

| 工作 | 路径前缀 | 按需阅读 |
| --- | --- | --- |
| 玩法与操控 | Docs/Game, Source/RidgeRide/Gameplay, Source/RidgeRide/Player | [玩法与体验](Docs/Game/玩法与体验.md) |
| 模块与参数 | Source/RidgeRide, Docs/Engineering | [工程与架构](Docs/Engineering/工程与架构.md#玩法模块) |
| 运动 | Source/RidgeRide/Simulation, Assets/Physics | [运动与接地](Docs/Engineering/工程与架构.md#运动与接地) |
| 界面与渲染 | Source/RidgeRide/UI, Source/RidgeRide/Debug, Assets/UI, Content/RidgeRide/UI, Docs/Game/GameUI | [显示与交互](Docs/Engineering/工程与架构.md#显示与交互) |
| 美术制作 | Assets/Characters, Assets/Vehicles, Scripts/Assets/Characters, Scripts/Assets/Vehicles, Docs/Art | [资产索引](Docs/Art/资产索引.md) · [模型规格](Docs/Art/Standards/模型验收通用约定.md#制作源与ue资源) |
| UE 迁移 | Content/RidgeRide, Scripts/Import | [资源迁移](Docs/Art/Standards/模型验收通用约定.md#制作源与ue资源) |
| 地图与世界 | Docs/Maps, Assets/Maps, Assets/Environment, Assets/WorldObjects, Assets/Roads, Content/RidgeRide/Maps, Content/RidgeRide/Environment, Scripts/Maps, Scripts/Assets/Environment, Config/RidgeScenes.json, Source/RidgeRide/World | [场地索引](Docs/Maps/场地索引.md) · [场景规范](Docs/Engineering/场景规范.md) |
| 工具 | Scripts | [脚本职责](Docs/Engineering/工程与架构.md#工具与脚本) |
| 构建与运行 | Scripts/Build, Scripts/Delivery, Scripts/Run, Source/RidgeRide/Launch | [运行参数](Docs/Engineering/运行参数.md) · [构建交付](.agents/skills/ridge-build-delivery/SKILL.md) |
| 验收与复现 | Docs/Testing, Scripts/Validation, Source/RidgeRide/Tests | [验收索引](Docs/Testing/验收索引.md) |

## 维护文档

每个事实只维护一处。Docs 正文标题下标明性质、状态和适用范围。操作流程放 .agents/skills，待办按[目标模板](Docs/Roadmap/目标模板.md)拆入阶段。项目现状只列版本、重点、暂停项和阻塞。目标完成后在里程碑留结论与证据，移除失效计划和引用。根目录与 Docs 不另设 README 或 TODO，全工程不设子目录协议。修改自动索引须同步生成器。变更后核对外部引用，运行 `./Scripts/Validation/Test-ProjectRules.ps1`，本机资料齐全时加 -StrictLocal。

## 不可越过的边界

- 只改授权域及相关测试。场景限地形、道路、环境与布置，不改人车板、通用镜头或物理。角色装备限指定 ID。物理、界面、构建各守本域。跨域问题记录版本、坐标、步骤，等待授权。保留他人改动与独立实验场。完整构建仅留最近五次，独立试玩副本另管，不顺带重构或加依赖。
- 同一骑手、装备、输入、初态和环境条件产生相同模拟结果。全场地共用玩法。禁止按场地名、版本、格式、入口、训练设施、模型名或渲染 LOD 改变运动与恢复。地图只供事实，模型、接触几何、物理属性独立维护。普通骑行不继承实验状态。
- 玩法固定 120 Hz，输入按时间戳消费，显示插值且默认不限帧。双人按席位隔离，调试只读模拟结果。自定义结构化消息统一用 Protobuf，按已批准的迁移范围实施，保留现有制作源和专用地形格式。
- 骑手与装备由 JSON 经脚本编译为 Protobuf，按稳定 ID 查表、按能力装配。禁止按具体人车板、菜单序号或资源路径写玩法特例。
- Sports 是唯一 Git 与 UE 5.9 工程根，入口 RidgeRide.uproject，玩法只在 Source/RidgeRide。Assets 存制作源，Content/RidgeRide 存 UE 资源。脚本归 Scripts。本机工作资料、临时文件、地图烘焙、报告和构建分别归 Saved 下的 Work、Temp、Maps、Reports、Packages。按[产物归属](Docs/Engineering/工程与架构.md#本机工作目录)选子目录，不向根层散写。Research 与 Content/Developers 仅本机，禁止打包。

## 先锁再写，交接后释放

使用 PowerShell 7.5+，在仓库根目录执行。代码、配置、公共脚本、共享 UE 资源写入，以及编译、导入、Cook、组包和交付都必须持有同一把根目录 code.lock。只读分析、独立 ID 制作、独立临时输出和运行独立包可并行。

1. 同一 PowerShell 会话运行 `./Scripts/Coordination/Enter-CodeLock.ps1 -Task '目标' -Scope '目录'`。原子创建失败每 15 秒重试。跨进程执行时先生成随机 RIDGE_LOCK_TOKEN，只在本会话各子进程传递，不写进项目或交接。禁止手工创建、覆盖或抢删锁。
2. 取得后重读 .llm/current_patch.md、等待期间 .llm/patches/ 新记录、受影响源码和 git status。运行 `./Scripts/Coordination/Get-CodeLock.ps1 -Heartbeat` 在各阶段更新心跳，不加参数可查询。PID 为取得锁的进程，短命令退出或心跳超时都不能证明锁已失效。异常退出先联系持有者，核实构建进程已退出、记录现场，经用户确认后恢复。
3. 持锁完成改动、构建、验证和必要的独立交付。成功或失败均执行 `./Scripts/Coordination/Exit-CodeLock.ps1 -Files ... -Changes ... -Impact ... -Build ... -Checks ... -Remaining ... -Next ... -Package ...`。只有持有者可释放，历史和当前交接写成功后才删锁。勿泄漏密钥。

## 验收和交付

- 本机画面性能验收必测原生 4K 最高游戏画质及最高阴影压力档，单人和左右分屏分列。保留历史同配置对照。
- 构建、启动和交付按[构建交付技能](.agents/skills/ridge-build-delivery/SKILL.md)。禁止私有启动参数。接地或运动改动必跑 [Test-Unified](Scripts/Validation/Test-Unified.ps1) 和 [Test-RideModes](Scripts/Validation/Test-RideModes.ps1)，核对 30/60/144/不限帧与真实地形。比赛功能需满员发车至重赛，每人每场只计分一次。
- 按范围实跑目标与回归，禁止跳过用例、降低标准或隐藏参数掩盖失败。列明版本、证据、失败和未测项，区分存在、编译、运行和真人验收。淘汰实现时留下现象、依据、决策和回归用例。
- 用户试玩必须完整复制至 .user/<版本描述>，禁止链接、覆盖、引用开发目录或共用存档。交付前从副本启动验证。
