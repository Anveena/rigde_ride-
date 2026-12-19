# J11 · 索道吊厢

[原网格](V01/Export/SM_J11.glb)采用米制 glTF，Y 轴朝上。含安装部分在内的 X、Y、Z 总跨度为 2.80 × 4.35 × 2.28 米。V01 由 [glacier_lift.py](../../../../Scripts/Assets/Environment/Alpes/glacier_lift.py) 生成，保留原点、图集布局和单一材质槽。

## V02 · Alpes 16 表面更新

吊厢原点位于钢缆，区分红漆、反光玻璃、橡胶包边和夹具钢材。使用 V01 网格搭配 1024 × 1024 像素的 [底色](V02/Textures/T_J11_Weathered_BaseColor.png)、[法线](V02/Textures/T_J11_Weathered_Normal.png)和 [ORM](V02/Textures/T_J11_Weathered_ORM.png)。ORM 的红、绿、蓝通道依次存放环境光遮蔽、粗糙度和金属度。

从工程根目录执行 `python -B Scripts/Assets/Environment/Alpes/hamlet_finish.py`，统一烘焙八组村落和索道材质。依赖 NumPy、SciPy 和 Pillow。[UE 导入脚本](../../../../Scripts/Import/import_alpes_hamlet.py) 可用 `-LookJ11` 单独更新 `/Game/RidgeRide/Environment/Field/J11/M_J11`。实机验收见[地图说明](../../../../Docs/Maps/Alpes/Alpes.md)。
