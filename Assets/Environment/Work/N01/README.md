# N01 · 风剪山地松

林线上方和稀疏林带。主干向局部 +X 倾斜，近地保留枯枝，较长的活枝集中在下风侧。建议相邻树的倾斜方向相近。

V01 地上高度 11.87 米，冠幅约 5.27 × 5.19 米，埋深 0.54 米。根颈原点落地，GLB 以米为单位、Y 轴朝上。[近景](V01/Export/N01.glb)和[远景](V01/Export/N01_LOD1.glb)分别为 5070 / 342 个三角面。共用单材质、双面遮罩及一张 [2048 × 2048 RGBA 图集](V01/Textures/T_N01_Foliage.png)。左侧 768 像素宽为树皮，右侧四格为枝梢。

[可编辑源](../../../../Scripts/Assets/Environment/Alpes/forest_variants.py)使用 NumPy、SciPy 和 Pillow。在工程根目录运行 `python -B Scripts/Assets/Environment/Alpes/forest_variants.py N01` 生成两档网格并检查法线、UV、三角形和嵌入图集。UE 目标目录为 `/Game/RidgeRide/Environment/Field/N01/`，视觉实例无碰撞，关卡接入状态见[地图记录](../../../../Docs/Maps/Alpes/Alpes.md)。

Blender 5.3 近景导出件检查：[斜视](V01/Review/Quarter.png) · [侧视](V01/Review/Side.png) · [背面](V01/Review/Back.png) · [俯视](V01/Review/Top.png) · [根部](V01/Review/Root.png)。预览保留地下部分。
