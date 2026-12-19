# 竞速 HUD 图标

[次数状态图](Review/Counts.png) · [分屏预览](../../../Docs/Game/GameUI/index.html)

| 图标 | 可用次数 | 矢量源文件 | 透明 PNG |
| --- | --- | --- | --- |
| 拳头 | ∞ | [Fist](Source/Fist.svg) | [Fist](Export/Fist.png) |
| 踢腿 | ∞ | [Kick](Source/Kick.svg) | [Kick](Export/Kick.png) |
| 棒球棍 | ∞ | [Bat](Source/Bat.svg) | [Bat](Export/Bat.png) |
| 酒瓶 | ×3 至 ×0 | [Bottle](Source/Bottle.svg) | [Bottle](Export/Bottle.png) |

图标使用 64 × 64 的 SVG 坐标和荧光黄绿色 #DCFF31。导出为 256 × 256 透明 PNG。底板、次数与耗尽时的灰色效果由界面绘制，图标内不含文字。

赛中只显示当前图标和次数。每个视口各自保存酒瓶余量，切换图标不恢复次数。预览中的重置操作仅供检查状态，尚未接入 UE 玩法。
