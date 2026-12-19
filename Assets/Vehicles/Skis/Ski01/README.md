# Ski01 · Atomic Redster G9 FIS Revoshock W 183

按 [Atomic 产品页](https://www.atomic.com/en-us/products/redster-g9-fis-revoshock-w-183-aa7023-202600) 与 [Atomic 目录](https://www.tanabesports.jp/ts/wp-content/uploads/2025/03/25-26_ATOMIC_USER.pdf#page=9) 的 AA0030562 取 183 cm、100 / 65 / 80.5 mm、30 m。依据[红色版原图](../../../../Research/Skis/Atomic/Redster%20G9%20FIS%20Revoshock%20W%20183/README.md) 布置五段 Revoshock、Carbon Boost 和 Icon 平台。官网图未装卡具，红黑固定器按目录推荐的 Icon RS 16 搭配估制。

[分件场景](Source/Ski01.blend) · [成对 GLB](Export/Ski01.glb) · [顶面](Textures/Top.png) · [板底](Textures/Base.png) · [验收记录](Review/模型验收.md)

## 建模选值

头宽、腰宽、尾宽站位为 67 / 1076 / 1792，前后支承线为 141 / 1781。头翘、最大拱高及尾翘为 50 / 5.5 / 6.4。靴底中心在 1019，较板中后移 104。 上述站位均自板头量取，单位为毫米。商品图中的可见轮廓用于估计站位，制造商未提供本次采用的截面、安装线和无载量测。侧切半径仅供识别型号。

Blender 使用米制，板头指向 −Y，骑手左侧为 +X。左右板中心为 X = ±190 mm。各板下的 Binding 挂接 BootSole、Toe、Heel，315 mm 靴底量规离支承面 53 mm，刹车收起。仅供内部静态展示与离线试配，未做固定器释放、板体形变或真实靴具安全验证。图案按标记位置重绘，未嵌入商品照。标识、图案及商品外观未确认发行许可。

## 从工程根复现

使用 Blender 5.3 及配套 Python，按 [Ski02 环境说明](../Ski02/README.md) 配置 Pillow、NumPy、python-fcl 和 Windows 字体。若沿用已有 512 × 8192 贴图，可跳过涂装脚本。以下命令会更新本款贴图和模型，另起新批次复测。

```powershell
$env:PYTHONPATH = Join-Path (Get-Location) 'Saved/Work/Tools/hero_deps'
& $env:BLENDER_PYTHON Scripts/Assets/Vehicles/ski_race_livery.py 1
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/ski01.py
& $env:BLENDER_PYTHON Scripts/Validation/review_snow.py Ski01 --batch ('race-' + (Get-Date -Format yyyyMMdd-HHmmss))
```

[规格入口](../../../../Scripts/Assets/Vehicles/ski01.py) · [板型与五金](../../../../Scripts/Assets/Vehicles/ski_race.py) · [涂装](../../../../Scripts/Assets/Vehicles/ski_race_livery.py)

## UE 选装

内部选装页使用 `/Game/RidgeRide/Vehicles/Skis/Ski01/SM_Ski01`。左右板合并展示。局内使用同类代理模型。见[导入与复验](../../../../Docs/Art/雪具模型索引.md#ue-选装)。
