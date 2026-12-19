# H01 · 沿街旅店

[原网格](V01/Export/SM_H01.glb)采用米制 glTF，Y 轴朝上。含安装部分在内的 X、Y、Z 总跨度为 12.76 × 14.15 × 10.10 米。V01 由 [village_houses.py](../../../../Scripts/Assets/Environment/Alpes/village_houses.py) 生成，保留原点、图集布局和单一材质槽。

## V02 · Alpes 16 表面更新

压低石灰墙面反光，木阳台、板瓦和玻璃分别设置表面反射。使用 V01 网格搭配 2048 × 2048 像素的 [底色](V02/Textures/T_H01_Weathered_BaseColor.png)、[法线](V02/Textures/T_H01_Weathered_Normal.png)和 [ORM](V02/Textures/T_H01_Weathered_ORM.png)。ORM 的红、绿、蓝通道依次存放环境光遮蔽、粗糙度和金属度。

从工程根目录执行 `python -B Scripts/Assets/Environment/Alpes/hamlet_finish.py`，统一烘焙八组村落和索道材质。依赖 NumPy、SciPy 和 Pillow。[UE 导入脚本](../../../../Scripts/Import/import_alpes_hamlet.py) 可用 `-LookH01` 单独更新 `/Game/RidgeRide/Environment/Field/H01/M_H01`。实机验收见[地图说明](../../../../Docs/Maps/Alpes/Alpes.md)。
