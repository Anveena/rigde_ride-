# Ski04 · Fischer RC4 Noize LT Pro + RC4 Z13 GW FF

按 [Fischer 套装 P06126](https://www.fischersports.com/fi_en/rc4-noize-lt-pro-rc4-z13-gw-ff/P06126) 与 [日版尺码表](https://www.fischersports.jp/products/alpine/rc4_noize_lt_pro) 选 173 cm，108 / 66 / 96 mm、M-Plate 和 RC4 Z13 GW Freeflex Brake 85。国际站半径 18 m 未单列尺码，173 cm 版按日版 17.5 m 标示。对照[正反面原图](../../../../Research/Skis/Fischer/RC4%20Noize%20LT%20Pro/README.md)，顶面第一支板尾可见 173。沿板身重绘深蓝斜体字、蓝色条阵、银灰底带和黄底三角标，减振铭牌和尾部护片单独建模。缺同款侧照和卡具微距，小字及矩阵码为示意。

[分件场景](Source/Ski04.blend) · [成对 GLB](Export/Ski04.glb) · [顶面](Textures/Top.png) · [板底](Textures/Base.png) · [验收记录](Review/模型验收.md)

## 建模选值

头宽、腰宽、尾宽设计站位为 67 / 986 / 1681，前后支承线为 141 / 1667。头翘、最大拱高及尾翘为 46 / 6.6 / 8.2。靴底中心在 986，较板中后移 121。原图转横后剔除投影，按可见轮廓约 2170 px 映射 1730 mm，印花和前后卡头随之定位。 上述站位均自板头量取，单位为毫米。商品图中的可见轮廓用于估计站位，制造商未提供本次采用的截面、安装线和无载量测。侧切半径仅供识别型号。

Blender 使用米制，板头指向 −Y，骑手左侧为 +X。左右板中心为 X = ±190 mm。各板下的 Binding 挂接 BootSole、Toe、Heel，315 mm 靴底量规离支承面 53 mm，刹车收起。仅供内部静态展示与离线试配，未做固定器释放、板体形变或真实靴具安全验证。图案按标记位置重绘，未嵌入商品照。标识、图案及商品外观未确认发行许可。

## 从工程根复现

使用 Blender 5.3 及配套 Python，按 [Ski02 环境说明](../Ski02/README.md) 配置 Pillow、NumPy、python-fcl 和 Windows 字体。若沿用已有 512 × 8192 贴图，可跳过涂装脚本。以下命令会更新本款贴图和模型，另起新批次复测。

```powershell
$env:PYTHONPATH = Join-Path (Get-Location) 'Saved/Work/Tools/hero_deps'
& $env:BLENDER_PYTHON Scripts/Assets/Vehicles/ski_race_livery.py 4
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/ski04.py
& $env:BLENDER_PYTHON Scripts/Validation/review_snow.py Ski04 --batch ('race-' + (Get-Date -Format yyyyMMdd-HHmmss))
```

[规格入口](../../../../Scripts/Assets/Vehicles/ski04.py) · [板型与五金](../../../../Scripts/Assets/Vehicles/ski_race.py) · [涂装](../../../../Scripts/Assets/Vehicles/ski_race_livery.py)

## UE 选装

内部选装页使用 `/Game/RidgeRide/Vehicles/Skis/Ski04/SM_Ski04`。左右板合并展示。局内使用同类代理模型。见[导入与复验](../../../../Docs/Art/雪具模型索引.md#ue-选装)。
