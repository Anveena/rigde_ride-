# J03 · 浅根与松针地被

用于 Alpes 林下，地表中心为原点。沿局部坡面展开弯曲浅根、分叉支根、松针与苔藓。V02 在两处根脚加入幼蕨，近景补充散落枝杈，远景保留主根、苔藓和幼蕨。glTF 使用米、Y 向上，表中水平跨度按 X、Z 排列。单槽 `J03Mat`，双面裁切阈值 0.46，两档共用内嵌 2048² RGBA 图集 `J03Mat_BaseColor`。

| V02 | 顶点 | 三角面 | 水平跨度 | 地上高度 | 地下深度 |
|---|---:|---:|---:|---:|---:|
| [LOD0](V02/Export/SM_J03.glb) | 1117 | 1160 | 2.363 × 1.822 米 | 0.140 米 | 0.151 米 |
| [LOD1](V02/Export/SM_J03_LOD1.glb) | 382 | 388 | 2.250 × 1.465 米 | 0.131 米 | 0.155 米 |

在工程根目录执行 `python Scripts/Assets/Environment/Alpes/understory.py`。脚本依赖 NumPy、SciPy、Pillow，读取 K03 和 J03 的 V01 文件并输出两件 V02。14 版试骑在 UE 原 J03 目录重导两档网格与图集。离线检查覆盖几何、透明轮廓和图集一致性，实机还需关注稀疏松针在远景的可见度。

[V01](V01/Export/SM_J03.glb) 为原版单档松针地被，沿用 [wild_groundcover.py](../../../../Scripts/Assets/Environment/Alpes/wild_groundcover.py)。旧脚本会一并重建 J01、J02 的 V01。
