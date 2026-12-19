# Ski03 · HEAD Worldcup Rebels e-Speed Pro

按 [HEAD 原厂 313226-set](https://www.head.com/nl_NL/product/worldcup-rebels-e-speed-pro-313226-set) 和 [26/27 目录](https://www.eski.sk/image/document/head-hardgoods-26-27-en.pdf#page=8) 选 180 cm，108 / 65 / 93 mm，全拱形，标称 20.5 m。参照 [Speed Blue 图库](../../../../Research/Skis/HEAD/Worldcup%20Rebels%20e-Speed%20Pro/README.md) 制作银色护头、两处 EMC 标和蓝白条纹。按目录所列 RACEPLATE WCR 14 SHORT 与 100963 PROTECTOR+ FREEFLEX ST 16 GW 85 估制外观。缺少同版完整底面与无透视侧面，黑底蓝标为估绘。

[分件场景](Source/Ski03.blend) · [成对 GLB](Export/Ski03.glb) · [顶面](Textures/Top.png) · [板底](Textures/Base.png) · [验收记录](Review/模型验收.md)

## 建模选值

头宽、腰宽、尾宽站位为 74 / 1064 / 1769，前后支承线为 165 / 1726。头翘、最大拱高及尾翘为 47 / 7.2 / 7.8。靴底中心在 1023，较板中后移 123。 上述站位均自板头量取，单位为毫米。商品图中的可见轮廓用于估计站位，制造商未提供本次采用的截面、安装线和无载量测。侧切半径仅供识别型号。

Blender 使用米制，板头指向 −Y，骑手左侧为 +X。左右板中心为 X = ±190 mm。各板下的 Binding 挂接 BootSole、Toe、Heel，315 mm 靴底量规离支承面 53 mm，刹车收起。仅供内部静态展示与离线试配，未做固定器释放、板体形变或真实靴具安全验证。图案按标记位置重绘，未嵌入商品照。标识、图案及商品外观未确认发行许可。

## 从工程根复现

使用 Blender 5.3 及配套 Python，按 [Ski02 环境说明](../Ski02/README.md) 配置 Pillow、NumPy、python-fcl 和 Windows 字体。若沿用已有 512 × 8192 贴图，可跳过涂装脚本。以下命令会更新本款贴图和模型，另起新批次复测。

```powershell
$env:PYTHONPATH = Join-Path (Get-Location) 'Saved/Work/Tools/hero_deps'
& $env:BLENDER_PYTHON Scripts/Assets/Vehicles/ski_race_livery.py 3
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/ski03.py
& $env:BLENDER_PYTHON Scripts/Validation/review_snow.py Ski03 --batch ('race-' + (Get-Date -Format yyyyMMdd-HHmmss))
```

[规格入口](../../../../Scripts/Assets/Vehicles/ski03.py) · [板型与五金](../../../../Scripts/Assets/Vehicles/ski_race.py) · [涂装](../../../../Scripts/Assets/Vehicles/ski_race_livery.py)

## UE 选装

内部选装页使用 `/Game/RidgeRide/Vehicles/Skis/Ski03/SM_Ski03`。左右板合并展示。局内使用同类代理模型。见[导入与复验](../../../../Docs/Art/雪具模型索引.md#ue-选装)。
