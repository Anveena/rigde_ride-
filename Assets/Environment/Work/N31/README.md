# N31 · 伏倒细草

Alpes 18 版路肩视觉件。七组疏密不同的干草和绿草顺车辙方向倒伏，各组之间保留裸土。建议沿道路长轴使用，在林床与压实土路之间错开，不形成连续硬边。

## V01

- 当前源文件为 [edge_grass.py](../../../../Scripts/Assets/Environment/Alpes/edge_grass.py)。安装 NumPy、Pillow、SciPy 后从工程根运行 `python -B Scripts/Assets/Environment/Alpes/edge_grass.py N31`。
- GLB 单位为米，Y 向上，X 为长轴，原点在地表中心。近景网格边界长 85 厘米、宽 24 厘米，地上高 8 厘米，根部下探约 2.1 厘米。草叶由透明遮罩裁剪，实际可见范围小于网格边界。
- [近景](V01/Export/N31.glb) 448 个三角面，[远景](V01/Export/N31_LOD1.glb) 84 个三角面，双面裁切材质共用一张 [2048 × 2048 RGBA 草叶图集](V01/Textures/N31_BaseColor.png)。图集由脚本生成，RGB 为 sRGB，A 为覆盖率。
- [Blender 预览](V01/Review/Quarter.png) 包含埋地部分。两档网格均经 verify_forest.read 检查。UE 接入由 [import_alpes_variants.py](../../../../Scripts/Import/import_alpes_variants.py) 处理，目标目录为 `/Game/RidgeRide/Environment/Field/N31`。关卡实测见[地图评审](../../../../Docs/Maps/Alpes/Alpes.md)。
