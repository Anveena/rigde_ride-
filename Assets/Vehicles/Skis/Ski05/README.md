# Ski05 · Stöckli Laser GS

按 [原厂产品页](https://www.stoeckli.ch/chde/ski/ski/race/laser-gs) 和 [2025/26 原厂目录](https://www.stoeckli.ch/media/contentmanager/content/File/Workbook-Winter-2025-26.pdf#page=18) 的 41010227-20 取 175 cm、118 / 68 / 97 mm 和 17.1 m。以 [红黑版原图](../../../../Research/Skis/St%C3%B6ckli/Laser%20GS/README.md) 的 SRT Black 搭配为准，选 SRT 12 Black（145163856）及 SRT Speed D20（113153033）。哑黑前爪、后跟支架与垫板刻度按比例估制，刹车取 80 mm。侧墙选黑色，完整板底缺照，仅按 Racing-Graphite 近似深色磨纹。

[分件场景](Source/Ski05.blend) · [成对 GLB](Export/Ski05.glb) · [顶面](Textures/Top.png) · [板底](Textures/Base.png) · [验收记录](Review/模型验收.md)

## 建模选值

头宽、腰宽、尾宽站位为 66 / 1012 / 1701，前后支承线为 156 / 1684。头翘、最大拱高及尾翘为 51 / 5.8 / 7.7。靴底中心在 993，较板中后移 118。以正顶图裁去白边后的约 2172 px 映射 1750 mm，分层描出红色条带、深色斜体字标及板尾 GS 175。 上述站位均自板头量取，单位为毫米。商品图中的可见轮廓用于估计站位，制造商未提供本次采用的截面、安装线和无载量测。侧切半径仅供识别型号。

Blender 使用米制，板头指向 −Y，骑手左侧为 +X。左右板中心为 X = ±190 mm。各板下的 Binding 挂接 BootSole、Toe、Heel，315 mm 靴底量规离支承面 53 mm，刹车收起。仅供内部静态展示与离线试配，未做固定器释放、板体形变或真实靴具安全验证。图案按标记位置重绘，未嵌入商品照。标识、图案及商品外观未确认发行许可。

## 从工程根复现

使用 Blender 5.3 及配套 Python，按 [Ski02 环境说明](../Ski02/README.md) 配置 Pillow、NumPy、python-fcl 和 Windows 字体。若沿用已有 512 × 8192 贴图，可跳过涂装脚本。以下命令会更新本款贴图和模型，另起新批次复测。

```powershell
$env:PYTHONPATH = Join-Path (Get-Location) 'Saved/Work/Tools/hero_deps'
& $env:BLENDER_PYTHON Scripts/Assets/Vehicles/ski_race_livery.py 5
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/ski05.py
& $env:BLENDER_PYTHON Scripts/Validation/review_snow.py Ski05 --batch ('race-' + (Get-Date -Format yyyyMMdd-HHmmss))
```

[规格入口](../../../../Scripts/Assets/Vehicles/ski05.py) · [板型与五金](../../../../Scripts/Assets/Vehicles/ski_race.py) · [涂装](../../../../Scripts/Assets/Vehicles/ski_race_livery.py)

## UE 选装

内部选装页使用 `/Game/RidgeRide/Vehicles/Skis/Ski05/SM_Ski05`。左右板合并展示。局内使用同类代理模型。见[导入与复验](../../../../Docs/Art/雪具模型索引.md#ue-选装)。
