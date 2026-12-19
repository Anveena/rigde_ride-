# N13 · 林下蕨丛

树荫中的幼蕨和成熟下垂叶。用于 Alpes 17 版沿路补植。根节点在地表，沿坡向布置，仅视觉用途，无碰撞。

## V01

- 源文件为 [verge_variants.py](../../../../Scripts/Assets/Environment/Alpes/verge_variants.py)，在工程根运行 `python -B Scripts/Assets/Environment/Alpes/verge_variants.py N13`。需要 NumPy、SciPy、Pillow。
- [近景](V01/Export/N13.glb) 为 1872 个三角面，[远景](V01/Export/N13_LOD1.glb) 为 272 个三角面。GLB 单位米，Y 向上。近景占地 1.17 × 1.16 米，地面以上 0.80 米，埋地 0.05 米。
- 单材质双面裁切，[2048 × 2048 RGBA](V01/Textures/N13_BaseColor.png) 两档共用，RGB 为 sRGB，A 为覆盖率。模型、色板和纹理均由项目脚本生成。外观参考为实拍与 [Poly Haven](https://polyhaven.com/a/fern_02)，未使用第三方模型文件。
- [Blender 近景](V01/Review/Quarter.png) 未放置地面，便于查看埋地部分。两档均已复查 GLB 索引、法向、UV、非退化三角形、图集和高度。UE 已导入网格、材质和图集至 `/Game/RidgeRide/Environment/Field/N13`，运行情况以[地图评审](../../../../Docs/Maps/Alpes/Alpes.md)为准。
