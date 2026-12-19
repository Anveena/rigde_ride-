# J04 · 木石山屋

[原网格](V01/Export/SM_J04.glb)采用米制 glTF，Y 轴朝上。含安装部分在内的 X、Y、Z 总跨度为 11.37 × 10.96 × 10.00 米。V01 由 [hamlet_street.py](../../../../Scripts/Assets/Environment/Alpes/hamlet_street.py) 生成，保留原点、图集布局和单一材质槽。

## V02 · Alpes 16 表面更新

区分银灰木板、深色石缝、板岩瓦和窗玻璃的反射。使用 V01 网格搭配 2048 × 2048 像素的 [底色](V02/Textures/T_J04_Weathered_BaseColor.png)、[法线](V02/Textures/T_J04_Weathered_Normal.png)和 [ORM](V02/Textures/T_J04_Weathered_ORM.png)。ORM 的红、绿、蓝通道依次存放环境光遮蔽、粗糙度和金属度。

从工程根目录执行 `python -B Scripts/Assets/Environment/Alpes/hamlet_finish.py`，统一烘焙八组村落和索道材质。依赖 NumPy、SciPy 和 Pillow。[UE 导入脚本](../../../../Scripts/Import/import_alpes_hamlet.py) 可用 `-LookJ04` 单独更新 `/Game/RidgeRide/Environment/Field/J04/M_J04`。实机验收见[地图说明](../../../../Docs/Maps/Alpes/Alpes.md)。
