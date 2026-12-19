# 模型碰撞实验场

> 技术设计 · 生效 · 模型碰撞实验场

打开试玩包里的 `CollisionLab.cmd`，从草丛前以 45 km/h 出发。默认单人、普通骑行、接触诊断页。也可在包目录里用 PowerShell 指定起点。

```powershell
./Start.cmd --scene CollisionLab --quick_start 1 --spawn Boulder --initial_speed 60 --enable_debug_hud 1 --debug_page contact
./Start.cmd --scene CollisionLab --quick_start 2 --spawn Bridge --enable_debug_hud 1 --debug_page contact
```

## 在同一局里换测试项

换点和重试需要开启调试、模拟正在运行、模式为 free 且未回放输入。调试关闭后 Home 恢复普通镜头操作。

| 操作 | 效果 |
| --- | --- |
| `[` 与 `]` | 上一项与下一项。所有本地席位同步换点 |
| Home | 用启动时的初速重试当前项 |
| Insert | 依次切换正常显示、叠加碰撞线框、仅显示碰撞线框。保留底层跑道、骑手和车辆 |
| PgUp、PgDn | PgUp 开关面板，PgDn 打开并切到下一页。CONTACT 页显示位置、支撑、接触编号、材质、触点和法线 |
| Pause、句号、逗号 | 暂停、单步、慢放 |
| F10 | 导出最近五秒记录。报告中附带当前测试点、接触事件和近似起始命令 |

绿色代表可穿越阻力区域，青色代表可骑面，红色代表实体。体积阻力没有撞击法线。换点会重置计时和输入，回放过程中禁用换点。命名点单人直达与单人换点从中心线出发。双人沿起点朝向的左右各偏移 1.9 米，窄目标需要转向对准。菜单进入、物理实验直道与自定义坐标的起步规则见[启动参数](../../Engineering/运行参数.md#出生位置与席位)。

## 命名起点

| 起点 | 测什么 | 建议对照 |
| --- | --- | --- |
| Grass | 18 块相互重叠的草丛 | 穿过中心和绕行，比较驶出速度 |
| Stone | 低矮碎片岩 | 轮胎能否顺着截面上升、回落 |
| Shrub | 高密灌木 | 对比草丛与灌木的速度损失 |
| Boulder | 赛道石障 | 用 8 和 52 km/h 比较低速阻挡与高速摔车。低速可持续踩踏接近 |
| Tree | 云杉树干和上部枝叶 | 对照树干正撞、擦边和侧面通过 |
| Barrier | 薄木栅栏 | 对比正撞与从上方越过 |
| LowEdge、HighEdge | 高 8.1 与 44 厘米的独立路肩截面 | 比较正冲、斜入和不同初速 |
| Bridge | 双向坡道、桥面和桥墩 | 沿 X 正方向上桥，桥面高 3.6 米 |
| Underpass | 相同平面坐标的下层通道 | 沿 Y 正方向在桥下通过，中心地面高 0 米 |

[布置清单](../../../Assets/Maps/CollisionLab/Placement/Objects.json)按米维护。起点和纵断面继续使用[场地定义](../../../Assets/Maps/CollisionLab/World.json)已有的厘米制。模型、尺寸、形状与触感调整见[世界物件和接触](../../Engineering/Architecture/世界物件和接触.md)。此场地用于验证单件和组合物件，综合操控仍用 RideLab，特技和分道回看仍用 StylePark。

## 复测

当前物件测试参见[按 ID 验证与接触矩阵](../../../.agents/skills/ridge-contact-qa/SKILL.md)，0026 的逐项对照见[规模回归](../../Roadmap/P00_底层架构与性能/阶段里程碑.md#0026-实测)。
