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
3. 保存 BuildInfo.json、各席位输入、轨迹与当次启动日志。使用原场地、模式、起步门、实验设置、出生点、装备和初速配合 --replay 重跑。输入文件按消费步、动作枚举、数值存储，仅用于同平台同一构建。报告中的近似起点命令用于局部查看，未恢复历史悬挂、姿态与输入。菜单导航、镜头和练习布局切换不计入骑行输入回放。
4. [Test-Reproduction.ps1](../../../Scripts/Validation/Test-Reproduction.ps1) 对同一组动作比较不限帧、30、60、144 FPS 前 360 步的事件。结果保存在 Saved/Reports/Tests/Unified 下。

## 专项练习

- 在 [StylePark](../../../Docs/Maps/StylePark/StylePark.md) 分别测主动跳、自然离地、中断、连续收招和双人计分。按[输入表](../../../Docs/Game/花式输入与体能.md)核对动作 ID、时序和落地。混合坡用 V 或十字键上换装，十字键下倒带。确认切换只影响本席，保留速度、体力、分数并重查支撑。
- 固定骑手相对位置，测左右方向、错侧、同时出手、越距、接触窗口和恢复。道具测遮挡、超距、无目标、争抢和同时输入，分别核对消耗和命中。镜头外提示不得串席。
- 比赛按[满员验收](../../../Docs/Testing/验收索引.md#比赛验收)运行到重赛。练习和压力负载不能替代正式比赛。留存失败样本、首个偏差、报告路径和未测项。
