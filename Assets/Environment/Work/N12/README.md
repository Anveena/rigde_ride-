# N12 · 白花草甸

湿润路肩上的白花、伴生宽叶草与禾草。用于 Alpes 17 版沿路补植。根节点在地表，沿坡向布置，仅视觉用途，无碰撞。

## V01

- 源文件为 [verge_variants.py](../../../../Scripts/Assets/Environment/Alpes/verge_variants.py)，在工程根运行 `python -B Scripts/Assets/Environment/Alpes/verge_variants.py N12`。需要 NumPy、SciPy、Pillow。
- [近景](V01/Export/N12.glb) 为 2124 个三角面，[远景](V01/Export/N12_LOD1.glb) 为 272 个三角面。GLB 单位米，Y 向上。近景占地 1.43 × 1.11 米，地面以上 0.81 米，埋地 0.07 米。
- 单材质双面裁切，[2048 × 2048 RGBA](V01/Textures/N12_BaseColor.png) 两档共用，RGB 为 sRGB，A 为覆盖率。模型、色板和纹理均由项目脚本生成。外观参考为实拍与 [Poly Haven](https://polyhaven.com/a/shrub_01)，未使用第三方模型文件。
- [Blender 近景](V01/Review/Quarter.png) 未放置地面，便于查看埋地部分。两档均已复查 GLB 索引、法向、UV、非退化三角形、图集和高度。UE 已导入网格、材质和图集至 `/Game/RidgeRide/Environment/Field/N12`，运行情况以[地图评审](../../../../Docs/Maps/Alpes/Alpes.md)为准。
