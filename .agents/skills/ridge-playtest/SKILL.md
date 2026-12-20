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
$ref="$PWD/Saved/Packages/Win64/Unified/CapacityG1502"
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
& $py -I -B -X utf8 "$v/check_input_reference.py" "$out/Reference" "$p0/${id}Fixed" "$out/Clock" "$p0/G1502Baseline"
if ($LASTEXITCODE) { throw 'Inspect clock and counter differences' }
~~~

- 先查 Full 的 Bike.log 中 FixedStepClock，核对编解码、越界、原文件保护和等待恢复。RidgeCursor 输出待消费队列及下一序号。这里只恢复对应步的输入队列，完整快照由 G17 验证。
- 检查 Replay/result.json 的错误、parity.csv 的 15 个席次及 rejections.csv 的 27 项。单人和分屏各录一次，每席 52 条。独立进程分别以不限帧、30、60、144 FPS 回放。记录与回放均取前 480 步，逐事件核对第 1 步 1 ms 按下、7 ms 松开、实际蓄力 6 ms，步界、迟到、同刻、清空、切换设备和模拟轴。录制目录为 local1 或 local2 下的 record，回放为 fps 加上限。首差见 first.csv，按 table、step、row 和 field 查各自 Saved/Reports/Tests/Ride 下的 consumed.csv、detail.csv 或 WorldData 下的 states.csv、steps.csv。commit 是采样实时时间，允许随帧率变化。负例按 reject 下的命令和原输入复跑，核对拒绝、RequestExitWithStatus 请求的状态和未就绪。外层启动器可能返回 0，须同时保留 run.json 与 game.log。
- 旧 CSV 单列 legacy-results.csv，同步按下和松开的蓄力仍为零，capture 为 -1。保留上文四档 360 步的独立事件回归。固定样本用 0014 原导出精度和新相对时钟各验一次。check_input_reference 的 G15 参考包和固定报告必须配对，另列旧机器精度产生的原值差异。历史基准不可覆盖。录制开销、热步分配和反馈延迟见[性能专项](../ridge-performance/SKILL.md#输入记录开销与延迟)。

## 专项练习

- 在 [StylePark](../../../Docs/Maps/StylePark/StylePark.md) 分别测主动跳、自然离地、中断、连续收招和双人计分。按[输入表](../../../Docs/Game/花式输入与体能.md)核对动作 ID、时序和落地。混合坡用 V 或十字键上换装，十字键下倒带。确认切换只影响本席，保留速度、体力、分数并重查支撑。
- 固定骑手相对位置，测左右方向、错侧、同时出手、越距、接触窗口和恢复。道具测遮挡、超距、无目标、争抢和同时输入，分别核对消耗和命中。镜头外提示不得串席。
- 比赛按[满员验收](../../../Docs/Testing/验收索引.md#比赛验收)运行到重赛。练习和压力负载不能替代正式比赛。留存失败样本、首个偏差、报告路径和未测项。
