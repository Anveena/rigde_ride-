---
name: ridge-playtest
description: 验证 RidgeRide 菜单、设备、双人分屏、跨地图操控、异常回放、花式、对抗与赛事时使用。
---

# RidgeRide 玩法与问题复现

从[测试选择](../../../Docs/Testing/验收索引.md)确定范围。使用匹配的同一完整包 $pkg 和新批次名 $id。操作以[按键](../../../Docs/Game/试玩指南.md)和[输入源码](../../../Source/RidgeRide/Player/Input/RidgeViewport.cpp)为准。

## INT 与 PHY

```powershell
./Scripts/Validation/Test-Unified.ps1 -Package $pkg -Suite Full -Batch "${id}Full"
./Scripts/Validation/Test-RideModes.ps1 -Package $pkg -Batch "${id}Modes"
./Scripts/Validation/Test-Cutbank.ps1 -Package $pkg -Batch "${id}Shoulders"
./Scripts/Validation/Test-LaunchOptions.ps1 -Package $pkg -Batch "${id}Launch"
./Scripts/Validation/Test-Reproduction.ps1 -Package $pkg -Batch "${id}Replay"
```

按影响选择，接地或运动改动必跑前两项和固定步回归。使用 [Read-AutomationResult.ps1](../../../Scripts/Validation/Read-AutomationResult.ps1) 结果检查 Missing、失败、实际发现的用例数及退出码。参数拒绝同时查日志、退出请求和未创建席位。快速进入和正常流程对齐，逐席检查加入、取消、返回焦点、断线与重连。模拟设备与真人手柄分别签收。

## 操控

固定装备、初态、输入与地表，比较制动距离、加速、限速、坡顶自然离地、主动跳和碰撞起跳。四档帧率与真实地形复核过障、支撑、落点和路肩。地图名、模式和重试不能改变响应，实验参数回到普通骑行后清零。对异常记录坐标、朝向、速度、席位和首个变化步。

## 复现异常

1. 用 --record 1 和 --enable_debug_hud 1 进入场地。PgUp 显隐，PgDn 翻页。F8 沿用接触点、法线与侧视调试。打开新面板时 Pause 暂停与恢复，句点单步，逗号切换四分之一速。关闭面板恢复正常时钟。
2. F10 保存两席各自最近五秒的逐步状态与事件。查看 Profile/Saved/Reports/Tests/Ride 或直接启动时的 RidgeRide/Saved/Reports/Tests/Ride。起跳区分按键与地形，碰撞记录类别和可用的对象编号，普通柱体可能只有类别。异常上升速度超过 30 m/s，或单步增加超过 24 m/s 且结果超过 10 m/s 时，自动保存触发点和约一秒后的报告。这些阈值仅触发记录，不修改物理。
3. 保存 BuildInfo.json、各席位输入、轨迹与当次启动日志。使用原场地、模式、起步门、实验设置、出生点、装备和初速配合 --replay 重跑。正常结束本局后取各席位的 inputs.pb。F10 刷出已消费事件，结束或重开才封口。双人把同一局的文件复制到新目录并分别取名 seat1.pb 和 seat2.pb，参数用 --replay "绝对目录/seat{seat}.pb"。使用同平台同一完整构建，核对[身份和时间口径](../../../Docs/Engineering/运行参数.md#记录与回放)。报告中的近似起点命令用于局部查看，未恢复历史悬挂、姿态与输入。菜单导航、镜头和练习布局切换不计入骑行输入回放。
4. [Test-Reproduction.ps1](../../../Scripts/Validation/Test-Reproduction.ps1) 对同一组动作比较不限帧、30、60、144 FPS 前 360 步的事件。结果保存在 Saved/Reports/Tests/Unified 下。

## 步内输入与旧样本

先跑上文 INT 与 PHY，再用同一完整包实跑 [输入专项](../../../Scripts/Validation/test_input_replay.py)。运行前核对项目代码锁与构建交付要求。目录必须全新。只有测试在隔离 UserDir 同时启用日志类别和标记文件时才向正常视口注入预定的键盘和模拟手柄事件。真人设备另验。

~~~powershell
$env:UE_59_ROOT=(Get-ItemProperty 'HKCU:/Software/Epic Games/Unreal Engine/Builds').'5.9'
$py="$env:UE_59_ROOT/Engine/Binaries/ThirdParty/Python3/3.13/Win64/python.exe"
$pkg=Get-Content Saved/Packages/Win64/Unified/current.txt -First 1
$refId="SnapG1703"
$ref="$PWD/Saved/Packages/Win64/Unified/$refId"
$id=Get-Date -Format yyyyMMdd-HHmmss
$out="$PWD/Saved/Reports/Tests/Input/$id"
$v="Scripts/Validation"
& $py -I -B -X utf8 -u "$v/test_input_replay.py" $pkg "$out/Replay"
if ($LASTEXITCODE) { throw 'Inspect result.json and first.csv' }
& $py -I -B -X utf8 "$v/test_input_replay.py" "$out/Recheck" --from-raw "$out/Replay"
if ($LASTEXITCODE) { throw 'Replay audit failed' }
& $py -I -B -X utf8 "$v/test_contact_index.py" $pkg "$out/Clock" Saved/Reports/Tests/WorldData/G15/G1502QA/Index
if ($LASTEXITCODE) { throw 'Historical clocks failed' }
& $py -I -B -X utf8 -u "$v/test_world_baseline.py" $pkg $ref "${id}Fixed"
if ($LASTEXITCODE) { throw 'Check fixed samples' }
$p0="$PWD/Saved/Reports/Tests/WorldData/P0"
& $py -I -B -X utf8 "$v/check_input_reference.py" "$out/Reference" "$p0/${id}Fixed" "$out/Clock" "$p0/${refId}Fixed" --relative-reference
if ($LASTEXITCODE) { throw 'Inspect clock and counter differences' }
~~~

- 先查 Full 的 Bike.log 中 FixedStepClock，核对编解码、越界、原文件保护和等待恢复。RidgeCursor 输出待消费队列及下一序号。这里只恢复对应步的输入队列，完整快照见[全局快照与中断恢复](#全局快照与中断恢复)。
- 检查 Replay/result.json 的错误、parity.csv 的 15 个席次及 rejections.csv 的 27 项。单人和分屏各录一次，每席 52 条。独立进程分别以不限帧、30、60、144 FPS 回放。记录与回放均取前 480 步，逐事件核对第 1 步 1 ms 按下、7 ms 松开、实际蓄力 6 ms，步界、迟到、同刻、清空、切换设备和模拟轴。录制目录为 local1 或 local2 下的 record，回放为 fps 加上限。首差见 first.csv，按 table、step、row 和 field 查各自 Saved/Reports/Tests/Ride 下的 consumed.csv、detail.csv 或 WorldData 下的 states.csv、steps.csv。commit 是采样实时时间，允许随帧率变化。负例按 reject 下的命令和原输入复跑，核对拒绝、RequestExitWithStatus 请求的状态和未就绪。外层启动器可能返回 0，须同时保留 run.json 与 game.log。
- 旧 CSV 单列 legacy-results.csv，同步按下和松开的蓄力仍为零，capture 为 -1。保留上文四档 360 步的独立事件回归。固定样本用 0014 原导出精度和新相对时钟各验一次。逐轮核对 native.txt 与 P7Matrix704 的几何、网格成员及全体支撑面，不能只看骑行路线。check_input_reference 需要另一份完整参考包及其匹配的固定报告。示例参考包轮转后，更新 refId 并核对对应的 BuildInfo。对 G16 起的局内时钟加 --relative-reference，逐行核对两版原值。原 G15 绝对时钟用例使用 CapacityG1502 和 G1502Baseline，省略该选项，另列旧机器精度产生的原值差异。旧包轮转后保留[原始对照](../../../Saved/Reports/Tests/Input/G16/InputG1603/Reference/)。历史基准不可覆盖。录制开销、热步分配和反馈延迟见[性能专项](../ridge-performance/SKILL.md#输入记录开销与延迟)。

## 全局快照与中断恢复

在项目根持锁，用配套的 Win64 Development 完整包和引擎 Python 运行。先做上文 INT、PHY 和输入专项。单独重跑 [快照专项](../../../Scripts/Validation/test_snapshot.py) 时每批新建目录。

~~~powershell
$env:UE_59_ROOT=(Get-ItemProperty 'HKCU:/Software/Epic Games/Unreal Engine/Builds').'5.9'
$py="$env:UE_59_ROOT/Engine/Binaries/ThirdParty/Python3/3.13/Win64/python.exe"
$pkg=Get-Content Saved/Packages/Win64/Unified/current.txt -First 1
$out="$PWD/Saved/Reports/Tests/Snapshot/$(Get-Date -Format yyyyMMdd-HHmmss)"
$v='Scripts/Validation/test_snapshot.py'
& $py -I -B -X utf8 -u $v "$out/Run" --package $pkg
if ($LASTEXITCODE) { throw 'Inspect result.json and the phase log' }
& $py -I -B -X utf8 $v "$out/Audit" --from-raw "$out/Run"
if ($LASTEXITCODE) { throw 'Snapshot audit failed' }
~~~

- 先查 Full 的 Bike.log，核对 FixedStepClock、IdentityOrder、Toss、PlayerContact 和局部倒带。目标等距、多人同刻接触、投掷和受击要在创建与席位置换后按玩家比较。检查替换目标和重复提交。
- capture/game.log 应发现 Bridges 和 Capture。核对两座桥的 West、East、Deck 六行 BridgeHit、材质、法线、旧句柄失效、换序及后续各 64 步。移动桥墩和同名新世界都须拒绝。restore/game.log 单独发现 Restore，检查 SnapshotReject 和成功重试。输入乱序、重复、过期、序号回退、错误代次、部件、历史、截断、错版、错局、错构建、内容与校验和错配，拒绝前后整份快照应一致。
- samples.csv 列出单席、双席和受控 16 席在离地、接触、投掷和倒带时的字节数与单次耗时，另有历史环回与暂停。单人投掷为无目标。capture 与 restore 各自 Saved/Reports/Tests/Snapshot 下保留原始 PB 和逐步表。g16-1 和 g16-2 走真实视口录制、封口回放和第 60 步离地恢复。逐席 52 个输入，前 12 个已消费，后 40 个只投递一次。
- [异常轮](../ridge-performance/SKILL.md#实机采样)在独立 UserDir 激活日志类别和检测文件，两席每 60 步共同落盘。只中断本轮进程树，检查 closed.json、interrupted.json 和 safe-步号.pb。临时文件不参与选择。continuous 与 resumed 各自启动，对齐 3000 步内的全部状态、事件、接触、输入和位置。重诊断耗时不作为实机性能结论。
- result.json 错误和 first.csv 差异均须为空。按 case、step、field 查第一处差异，结合 command.txt、game.log、原始队列及上一个安全步复跑。P08 用 [同版身份约定](../../../Docs/Engineering/Architecture/模拟快照.md) 与 p08.csv 对齐，保留构建和 samples.csv，时长另列。本机跨进程通过不代表双机通过。

## 世界生命周期与连续换图

INT-04 在 Win64 Development 完整包运行。使用引擎 Python、独立 UserDir 和全新批次，先核对上文 INT 与 PHY。脚本按[世界切换接口](../../../Docs/Engineering/Architecture/从启动到落地.md#世界切换与菜单接口)做正常及异常切换，不改发行清单。只在诊断日志类别和隔离标记文件同时有效时采集固定输入样本。

~~~powershell
$env:UE_59_ROOT=(Get-ItemProperty 'HKCU:/Software/Epic Games/Unreal Engine/Builds').'5.9'
$py="$env:UE_59_ROOT/Engine/Binaries/ThirdParty/Python3/3.13/Win64/python.exe"
$pkg=Get-Content Saved/Packages/Win64/Unified/current.txt -First 1
$out="$PWD/Saved/Reports/Tests/Lifecycle/$(Get-Date -Format yyyyMMdd-HHmmss)"
$v='Scripts/Validation/test_world_travel.py'
& $py -I -B -X utf8 -u $v "$out/Run" --package $pkg
if ($LASTEXITCODE) { throw 'Inspect result.json, game.log and resources.csv' }
& $py -I -B -X utf8 $v "$out/Audit" --from-raw "$out/Run"
if ($LASTEXITCODE) { throw 'Travel audit failed' }
~~~

- ColdSingle 和 ColdSplit 从 CollisionLab 直达，P1 选 Rider11。CycleSingle 和 CycleSplit 各用一个进程，从菜单进入 CollisionLab，返回菜单，进入 RideLab，修改重力并进入接触练习，重赛 RideLab，进入 StylePark，再进 CollisionLab。每轮另进一份新实例名场地并退出。前 2 轮各场地至少骑满 300 步预热，随后 20 轮。最后加载 numeric 与 letters 各百万件并分别退出。
- 查 game.log 的 TravelRejected 和 TravelVisit，缺文件、末块 CRC、非法出生点、关卡切换后显示块截断、已装配后取消、替换及迟到回调均须安全处理。检查旧世界、候选、Actor 和接触句柄失效，分屏布局、设备、选装与玩家键保留，练习参数和输入清零。逐赛局 CSV 对比 120 步的全席状态、事件、接触与输入计数。真实 ID 单独判重，逐步摘要另用固定诊断键。首差见 first.csv。
- 每个进程的 Saved/Reports/Tests/Lifecycle/resources.csv 记录资源曲线。核对每次首次访问与退出，映射项清空，原始 mapBytes 回到全新空表 emptyBytes，实例装配的名称数与字节增量均为零。检查预热后相同阶段的全局名称池、Actor、组件、对象数、工作集、进程提交量、分配器在用字节与 DXGI 本地显存，追查持续增长。对照 TravelName 查新增名称，再比对每轮新名称场地装配前、首次访问和退出后的记录。结合 inventory.csv 首尾键、WorldCapacity 与每轮数据判定。功能诊断不作呈现性能结论。
- 对照 command.txt、run.json 与 BuildInfo，按相同输入在新目录重跑。自动化设备与真实手柄分列。流送复测使用 [PERF-05 多席实验包](../ridge-performance/SKILL.md#多席与高速流送)。A 与 A2 等待分区发布后采样，离开时保留一笔未完成前瞻。按世界、票号检查取消、关闭和迟到发布。若名称池变化，查 TravelName 并保留原失败，独立重跑全部轮次，不剔除新增名称。
- 连续换图进程在首轮前分别向默认前台和后台队列投递有超时的等待任务。查 TravelWarm，确认任务全部收回后才进入两轮完整场地预热。直达冷启动保持原路径。核对整个热态的全部名称和字节数。
- 如果新增项为 UE 的 Standby 工作线程和对应 STATGROUP_Threads，另在新目录为采集与复算都附加 --precreate-workers。该诊断组仅使用引擎自带的 -TaskGraphUseDynamicThreadCreation=0 预建全部工作线程，线程上限、轮次、资源计数和判定不变。核对 result.json 的 workers 和每个 command.txt，禁止混用默认组与预建组。对照组不替代默认启动结果。

## 人车板资源加载与回收

INT-05 从上一节初始化引擎、包和 Python。按[构建交付](../ridge-build-delivery/SKILL.md)持锁在工程根操作。原版先跑下节基线。候选用当前源码的 Win64 Development 完整包。保持其他 UE 进程关闭，单独运行[连续换图](#世界生命周期与连续换图)并将 $travel 指向原始批次。依次执行下面的命令。

~~~powershell
$id='Gear'+(Get-Date -Format yyyyMMddHHmmss)
$out="$PWD/Saved/Reports/Tests/Loadout/G25/$id"
$exp="$PWD/Saved/Packages/Win64/Experiments/$id"
$v='Scripts/Validation'
function Invoke-GearCheck([string]$Name,[Parameter(ValueFromRemainingArguments)][string[]]$Options) {
    & $py -I -B -X utf8 -u "$v/$Name.py" @Options
    if ($LASTEXITCODE) { throw "$Name failed with $LASTEXITCODE" }
}
Invoke-GearCheck test_gear_cycle "$out/Run" '--package' $pkg
Invoke-GearCheck test_gear_cycle "$out/Audit" '--from-raw' "$out/Run"
Invoke-GearCheck test_gear_cycle "$out/Screen" '--package' $pkg '--screen'
Invoke-GearCheck test_gear_cycle "$out/ScreenAudit" '--from-raw' "$out/Screen" '--screen'
Invoke-GearCheck test_loadout_dependencies audit $pkg "$out/Cook"
Invoke-GearCheck test_loadout_dependencies expand $pkg "$out/Expand" $id
~~~

- [请求与换装](../../../Scripts/Validation/test_gear_cycle.py)每项单启。Requests 从空的进程资源池检查封面，五轮各快速移动 40 次，双席同选、异选、确认与取消，分别查当前代次、共享数、过期访问和可回收性。检查 Saved/gear-cycle.csv 各阶段根数、实际网格对象、进程工作集与显存。阶段 3 强制回收后只应有同一骑手和两辆车，阶段 5 为返回菜单，阶段 6 再清扫后不得有模型，保留封面。另查零预算拒绝、取消在途读、错误类型和异世界票号。强制回收仅作引用诊断。
- Display 在 CollisionLab 双席静止闸门交替延迟一侧八个显示帧。每轮至少 12 帧，逐席检查 Saved/ride-display.csv 的 target 与 swap 相同，投影高度至少 12 像素，车轴或板底对现有接触代理误差至多 0.05 cm，检查 Gear1 至 Gear4 原图、可见部件和迟到时另一席可用。detail 表示展示网格已送到装配检查，名义尺寸与运动几何的差另列。对手远近为两视口需求测试，正式模型由 P02 再验。Solo、Split 走真实选装入口。Screen 用同一回放按原生 4K 最高游戏档和最高阴影档各跑单人、分屏，核对进程、装具顺序、换装帧 GearView 视口尺寸和热步分配。load.csv 另记 UE 应用全屏请求前的首帧尺寸。只证明短程功能。
- [依赖核对](../../../Scripts/Validation/test_loadout_dependencies.py)从正式容器解析导入与块。按 selection.json 的 ID 关联 roots.csv、closures.json、packages.json 和九个 controls.json 反例。扩容只追加复用现有展示资源的定义到 4,096 项。下节统计后另运行下行，即使性能待验仍复核完整日志，缺测时须保留错误。按 events.csv 的路径和行号回查，usage.csv 对照唯一请求集合。Cook 展开量、容器压缩量、UE 根对象独占估算和实际进程计数分列。travel-curve.csv 按每次切换核对归还额度、世界、席位与驻留。错误时按 command.txt 与对应 BuildInfo 在新 UserDir 复跑。另跑 [DATA-05](../ridge-model-capability-qa/SKILL.md#人车板目录与装配) 中的菜单变体、坏能力和逐步回放。

~~~powershell
Invoke-GearCheck test_loadout_dependencies audit $pkg "$out/Dependencies" '--logs' "$out/Compare" '--travel' $travel
~~~

### 选装与换装资源对照

在项目根用引擎 Python 3.13 串行运行 [test_loadout_resources.py](../../../Scripts/Validation/test_loadout_resources.py)。$pkg 为候选完整包，$exp 为同包扩大未选库存的副本，$out 为新的绝对报告目录。冻结的原版 $before 只作逐步对照和描述性基线。另行冻结时向脚本传新目录和 --package 原包路径。

~~~powershell
$before="$PWD/Saved/Reports/Tests/Loadout/G25/Before"
$bench='Scripts/Validation/test_loadout_resources.py'
& $py -I -B -X utf8 -u $bench "$out/Compare" --package $pkg --expanded $exp --reference $before --full
$measured=$LASTEXITCODE
& $py -I -B -X utf8 $bench "$out/Review" --from-raw "$out/Compare" --reference $before
if ($LASTEXITCODE -ne $measured -or $measured) { throw "Check G25 result, code $measured" }
~~~

- 完整组共 144 次 1600 × 900 离屏启动。每路线 AA、AAReview 两侧都用基包，AB、ABReview 以 A 基包对 B 扩容。每批每侧第 0 轮另列，五轮热态逐轮逆序，复核批从相反方向开始。只传 --cases Solo Split 或 --cases Swap 可分开调度。不带 --full 仅做 AB 诊断，不能签收性能。若自动化日志在退出标记前截断，保留整批失败。另建目录加 --flush-menu-log 对缺测路线全组启用 UE -forcelogflush，独立复核，禁止补入原批。复现 StreamG2504 时在上面的 --full 后加 --flush-menu-log，两个菜单组全程启用，换装组不启用。每轮新 UserDir 和进程，系统与驱动全局缓存未清。
- 另测换装跨版时将 --expanded $exp 改为 --previous $old --cases Swap。保留 --full 和 --reference，$old 须为前测同一完整包。两组 AA 使用候选版，AB 两批为 A 前版、B 候选版。要求目录、地图、IoStore、引擎和配置相同，单列可执行文件、Pak 及数据清单差异。这组不用于库存扩容判定。
- Solo、Split 走 RideLab 的选装测试。preview_ms 从 Test Started 到所有最终所选装备首次出现 Nanite 代理检查日志，ready_ms 到双方 RidgeReady，含自动化等待。检查 runs.csv 的逐轮结果和 game.log 的实际装配。Swap 沿用 G23 双席 CollisionLab 换装，ready_ms 和 draw_ms 按 G13 进程时钟。第 290、430 步切换，第 350 步重置，分别取前后 12 步相交的最大绘制间隔。前 620 步逐席核对状态、输入和事件，121 至 620 步检查固定步和绘制间隔。检查 first.csv 和热步分配。离屏绘制不代表实机呈现。
- curve.csv 以末席就绪为零。每 50 ms 后采集一次 Win32 进程读计数和工作集、PDH GPU Process Memory 本地使用量，保留实际采样时刻。read_mib 为最后采样的累计传输量，含缓存与非模型读取，read_to_ready_mib 按各边界前最近样本作差，Swap 起点取目录日志。peak_mib 取工作集峰值计数，gpu_mib 是采样峰值，短峰可能漏记。逐进程查 process.csv、counter-errors.json、CPU 记录与原始命令，回收另核对 INT-04。
- 由 [G13](../ridge-performance/SKILL.md#同版与跨版) 复算 summary.csv、pairs.json 和 decisions.json。首个可用预览沿用首帧容差。读取量、显存和换装窗口最大值单列。代码位 1 为功能失败，2 为超限，4 为缺测，8 为波动待验。保留原失败位与逐项判定。

## 比赛空间与路线

RACE-02 使用与源码匹配的 Win64 Development 完整包。先核对[构建与版本](../ridge-build-delivery/SKILL.md)和[查询基线](../ridge-contact-qa/SKILL.md#统一世界空间查询)。下面的 $id 每次换新，$pkg 和 $py 沿用步内输入小节。样本在独立 UserDir 内使用 CollisionLab 平面与[隔离接触几何](../../../Source/RidgeRide/Tests/World/CourseFixture.h)，不改打包清单。

~~~powershell
$out = "$PWD/Saved/Reports/Tests/WorldData/G26/$id"
& $py -I -B -X utf8 -u Scripts/Validation/test_course.py $pkg $out
if ($LASTEXITCODE) { throw 'Course replay failed' }
& $py -I -B -X utf8 -u Scripts/Validation/test_course.py verify $out
if ($LASTEXITCODE) { throw 'Course reference comparison failed' }
~~~

- [样本生成器](../../../Scripts/Validation/course_fixture.py)可单独传一个新目录。Input 中 space.pb 为有向路线和 16 个发车位，controls.pb 为[可控输入](../../../Source/RidgeRide/Tests/World/RaceDriver.h)，replay.pb 是逐步几何轨迹。expected.pb 按[独立预期](../../../Scripts/Validation/course_tracks.py)手写，不交给程序。检查 rejected.txt 的 12 类离线负例。
- Run/game.log 应有 Controls 和 Geometry 各一次 Success。检查两个赛局的 128 条 CourseInput，按玩家键、代次、装备和消费步核对时间与动作。驱动只给当前步的输入，调用方按正常路径入队。跨局和换代拒绝，同步重试不推进读游标。各席独立跑六步，不能据此声称已经在正式循环创建 16 席。
- 核对两次 CourseGeometry 的世界、版本及接触摘要，11 条 CourseReject 和缺区、过期、空图、无赛事断言。Run/Saved/Temp/Course 的 forward 与 reverse 各有 9,616 行采样和一份 graph.csv 后缀的转向表。按[空间契约](../../../Docs/Engineering/Architecture/地图接入与试错记录.md#比赛空间契约)穷举路径与线段，比对 G20 全量命中、层、材质、障碍和区域。第 240 步第 1、2 席平面坐标相同，桥下可见前方障碍，桥面为木材。第 3 至 5 席依次经过支路、切弯和离线重入。
- 对照 forward-events.csv 与 reverse-events.csv 的 18 条到面记录，含 2 条逆向、3 条界外。按步号和玩家键排序仅为复算。游戏未产出记录时查原始日志，首次差异按玩家、步号、线段与交点定位，保留失败目录后另开批次。verify 仅重算存量几何结果。正式判定、积分、清理与重赛另按 RACE-01 验收。

## 正式循环受控席位

RACE-03 用与源码匹配的 Win64 Development 全包，在项目根持锁，按步内输入一节准备 $pkg、$py 和 UE_59_ROOT。先跑上节 RACE-02、INT 与 PHY 和[统一世界空间查询](../ridge-contact-qa/SKILL.md#统一世界空间查询)。用 [G22 分区实验](../ridge-performance/SKILL.md#多席与高速流送)的 split 入口，原版清单和旧 Scale 测试保留。每批换新目录。全批串行，避免并发构建或其他 UE 进程。

~~~powershell
$id = 'Grid' + (Get-Date -Format yyyyMMddHHmmss)
$out = "$PWD/Saved/Reports/Tests/WorldData/G27/$id"
$trial = "$PWD/Saved/Packages/Win64/Experiments/$id-Stream"
$v = 'Scripts/Validation'
& $py -I -B -X utf8 -u "$v/test_stream_multiseat.py" split $pkg "$out/$id"
if ($LASTEXITCODE) { throw 'Partition fixture' }
& $py -I -B -X utf8 -u "$v/test_grid_departure.py" "$out/Leave" --package $trial
if ($LASTEXITCODE) { throw 'Grid departure' }
& $py -I -B -X utf8 -u "$v/test_grid_departure.py" "$out/LeaveAudit" --from-raw "$out/Leave"
if ($LASTEXITCODE) { throw 'Grid departure audit' }
& $py -I -B -X utf8 -u "$v/test_grid.py" "$out/Run" --package $trial
if ($LASTEXITCODE) { throw 'Check result.json and original logs' }
& $py -I -B -X utf8 -u "$v/test_grid.py" "$out/Audit" --from-raw "$out/Run"
if ($LASTEXITCODE) { throw 'Grid audit' }
~~~

- [专项](../../../Scripts/Validation/test_grid.py)先跑 Single 单席 180 步。两种编组在 60、30、144、不限帧各跑 Forward 和 Reverse，随后 Screen 原生 4K 最高游戏画质与最高阴影各跑单人、分屏。检查 21 次启动的 command.txt、game.log、run.json、cpu.json 和 trace.jsonl。仅在复现时附加 --only Reverse-2-60 等名称。子集不能签收完整矩阵。从后台 CPU 记录检查是否同时运行其他 RidgeRide 进程，如有则保留诊断并另开完整批次。逐步诊断开销计入进程峰值，不能用这些帧间隔签收呈现速度。
- 每次启动用独立 UserDir，检查 Saved/Temp/ObjectTrial 下 space.pb、27001.pb、27002.pb。发车位来自隔离平面，初速 250 km/h。第 2 席刹车并在第 130 至 166 步转向，检查转入时的预取。设备仍只绑定本地玩家，自动化用同一组带时间戳输入控制全部席位。[游戏循环](../../../Source/RidgeRide/Framework/RideGrid.cpp)按身份取输入，等页重试不重复入队。[用例](../../../Source/RidgeRide/Tests/Integration/GridRunTests.cpp)按局核对离席、旧代次拒绝和第 16 槽替换。每局 1,800 步，检查 tracks.csv 与 inputs.csv 中的玩家、装备、代次、步号和序号。events.csv 按提交顺序记录，核对同时出手、互投、命中和多人接触。交错换装、恢复上车后，第 601 至 900 步倒带汇合，再逐人核对有向终点的正向穿越。
- Reverse 反转对手创建、全员遍历与流送读取。第 10 步末席推进后及首次飞行即将命中时请求未驻留区域，按 GridRollback 和前后两份 PB 逐字节核对整步未提交。第 55 步保存全员快照，反序组恢复后继续。核对 steps.csv 的摘要、提交次数、世界批次和重试次数，同时按玩家键复核每步的轨迹和交互明细，等待按建席、缺区注入、倒带及普通骑行分列。世界实例 ID 随进程改变，快照绑定真实世界。跨进程摘要只对世界键采用固定样本值。查首差文件的局、步与字段，回到逐人轨迹及交互表定位。
- [视口复核](../../../Scripts/Validation/grid_visibility.py)按 resources.csv 和 views.csv 逐帧核算。实见采用已注册的车轮或雪具与头盔代理、最近 0.25 秒上屏、各自视口内投影高度至少 12 像素及两条世界视线。UE 上屏时间跨视口共享，真人辨识和逐像素遮挡另验。在第 320 至 500 步核对横向间距超过 30 米，分屏须有同一帧各自的本地代理实见且不落在另一侧视口内。核对两侧去重并集、离屏更新、共享根对象与借用量。检查分区预留加装备借用和整个进程的工作集、提交、DXGI 采样峰值与剩余预算。显存短峰可能未采到。

- [中途离席](../../../Scripts/Validation/test_grid_departure.py)单独启动。第 55 步，第 15 席投向第 16 席的道具仍在飞行。先验直接省掉目标会使快照被拒，再正式离席。核对 remaining.pb 只移除离场席，并使其余人当前、前一步和可达倒带历史中锁定该代次的投掷失效。原 16 席快照不可恢复到 15 席。新快照恢复后余下 15 席推进至第 100 步，无迟到命中。

## 专项练习

- 在 [StylePark](../../../Docs/Maps/StylePark/StylePark.md) 分别测主动跳、自然离地、中断、连续收招和双人计分。按[输入表](../../../Docs/Game/花式输入与体能.md)核对动作 ID、时序和落地。混合坡用 V 或十字键上换装，十字键下倒带。确认切换只影响本席，保留速度、体力、分数并重查支撑。
- 固定骑手相对位置，测左右方向、错侧、同时出手、越距、接触窗口和恢复。道具测遮挡、超距、无目标、争抢和同时输入，分别核对消耗和命中。镜头外提示不得串席。
- 比赛按[满员验收](../../../Docs/Testing/验收索引.md#比赛验收)运行到重赛。练习和压力负载不能替代正式比赛。留存失败样本、首个偏差、报告路径和未测项。
