# J06 · 村道路灯

[原网格](V01/Export/SM_J06.glb)采用米制 glTF，Y 轴朝上。含安装部分在内的 X、Y、Z 总跨度为 1.23 × 4.72 × 0.65 米。V01 由 [hamlet_street.py](../../../../Scripts/Assets/Environment/Alpes/hamlet_street.py) 生成，保留原点、图集布局和单一材质槽。

## V02 · Alpes 16 表面更新

区分灯罩、深色钢、铜绿和黄铜收边，白天不添加自发光。使用 V01 网格搭配 1024 × 1024 像素的 [底色](V02/Textures/T_J06_Weathered_BaseColor.png)、[法线](V02/Textures/T_J06_Weathered_Normal.png)和 [ORM](V02/Textures/T_J06_Weathered_ORM.png)。ORM 的红、绿、蓝通道依次存放环境光遮蔽、粗糙度和金属度。

从工程根目录执行 `python -B Scripts/Assets/Environment/Alpes/hamlet_finish.py`，统一烘焙八组村落和索道材质。依赖 NumPy、SciPy 和 Pillow。[UE 导入脚本](../../../../Scripts/Import/import_alpes_hamlet.py) 可用 `-LookJ06` 单独更新 `/Game/RidgeRide/Environment/Field/J06/M_J06`。实机验收见[地图说明](../../../../Docs/Maps/Alpes/Alpes.md)。
