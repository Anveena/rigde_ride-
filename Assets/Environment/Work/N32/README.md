# N32 · 苔藓混生幼苗

Alpes 18 版林缘视觉件。八处小型植丛混合草丝、低矮苔藓和较长幼苗，株间保留空隙。建议在压实土路外侧顺坡布置，与伏倒细草、蕨丛交错。

## V01

- 当前源文件为 [edge_grass.py](../../../../Scripts/Assets/Environment/Alpes/edge_grass.py)。安装 NumPy、Pillow、SciPy 后从工程根运行 `python -B Scripts/Assets/Environment/Alpes/edge_grass.py N32`。
- GLB 单位为米，Y 向上，X 为长轴，原点在地表中心。近景网格边界长 75 厘米、宽 43 厘米，地上高 15 厘米，根部下探约 2.3 厘米。叶片由透明遮罩裁剪，实际可见范围小于网格边界。
- [近景](V01/Export/N32.glb) 448 个三角面，[远景](V01/Export/N32_LOD1.glb) 96 个三角面，双面裁切材质共用一张 [2048 × 2048 RGBA 植株图集](V01/Textures/N32_BaseColor.png)。图集由脚本生成，RGB 为 sRGB，A 为覆盖率。
- [Blender 预览](V01/Review/Quarter.png) 包含埋地部分。两档网格均经 verify_forest.read 检查。UE 接入由 [import_alpes_variants.py](../../../../Scripts/Import/import_alpes_variants.py) 处理，目标目录为 `/Game/RidgeRide/Environment/Field/N32`。关卡实测见[地图评审](../../../../Docs/Maps/Alpes/Alpes.md)。
