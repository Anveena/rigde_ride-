# J10 · 索道塔架

[原网格](V01/Export/SM_J10.glb)采用米制 glTF，Y 轴朝上。含安装部分在内的 X、Y、Z 总跨度为 4.45 × 16.56 × 6.00 米。V01 由 [glacier_lift.py](../../../../Scripts/Assets/Environment/Alpes/glacier_lift.py) 生成，保留原点、图集布局和单一材质槽。

## V02 · Alpes 16 表面更新

镀锌塔架、橡胶滑轮、混凝土基座分别设置氧化斑、积尘和粗糙度。使用 V01 网格搭配 1024 × 1024 像素的 [底色](V02/Textures/T_J10_Weathered_BaseColor.png)、[法线](V02/Textures/T_J10_Weathered_Normal.png)和 [ORM](V02/Textures/T_J10_Weathered_ORM.png)。ORM 的红、绿、蓝通道依次存放环境光遮蔽、粗糙度和金属度。

从工程根目录执行 `python -B Scripts/Assets/Environment/Alpes/hamlet_finish.py`，统一烘焙八组村落和索道材质。依赖 NumPy、SciPy 和 Pillow。[UE 导入脚本](../../../../Scripts/Import/import_alpes_hamlet.py) 可用 `-LookJ10` 单独更新 `/Game/RidgeRide/Environment/Field/J10/M_J10`。实机验收见[地图说明](../../../../Docs/Maps/Alpes/Alpes.md)。
