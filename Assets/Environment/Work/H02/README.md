# H02 · 木板农舍

[原网格](V01/Export/SM_H02.glb)采用米制 glTF，Y 轴朝上。含安装部分在内的 X、Y、Z 总跨度为 9.98 × 11.81 × 8.40 米。V01 由 [village_houses.py](../../../../Scripts/Assets/Environment/Alpes/village_houses.py) 生成，保留原点、图集布局和单一材质槽。

## V02 · Alpes 16 表面更新

增加木板风化、细裂和雨渍，石砌墙脚使用低反射粗糙表面。使用 V01 网格搭配 2048 × 2048 像素的 [底色](V02/Textures/T_H02_Weathered_BaseColor.png)、[法线](V02/Textures/T_H02_Weathered_Normal.png)和 [ORM](V02/Textures/T_H02_Weathered_ORM.png)。ORM 的红、绿、蓝通道依次存放环境光遮蔽、粗糙度和金属度。

从工程根目录执行 `python -B Scripts/Assets/Environment/Alpes/hamlet_finish.py`，统一烘焙八组村落和索道材质。依赖 NumPy、SciPy 和 Pillow。[UE 导入脚本](../../../../Scripts/Import/import_alpes_hamlet.py) 可用 `-LookH02` 单独更新 `/Game/RidgeRide/Environment/Field/H02/M_H02`。实机验收见[地图说明](../../../../Docs/Maps/Alpes/Alpes.md)。
