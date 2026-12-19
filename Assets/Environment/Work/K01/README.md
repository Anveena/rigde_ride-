# K01 · 高干针叶树

## V02 · Alpes 14 试骑

冷杉的主干在上段随风弯曲。十三层轮枝沿高度疏密交错，受风侧枝条缩短。每根主枝带六束下垂的次生枝，靠地处保留断枝。远景用同方位的弯曲叶带和垂枝代替细枝。

| 导出文件 | 顶点 | 三角面 | 水平跨度（米） | 地上高度（米） |
| --- | ---: | ---: | --- | ---: |
| [近景 LOD0](V02/Export/SM_K01.glb) | 4923 | 4406 | 4.019 × 4.627 | 19.069 |
| [远景 LOD1](V02/Export/SM_K01_LOD1.glb) | 620 | 400 | 3.824 × 4.317 | 19.097 |

地表树干中心作为原点，glTF 米制 Y 向上。两档下埋 0.55 米，近景最低叶簇约 4.64 米，实际高度随地图实例缩放。沿用 `K01Tree` 单材质和 0.47 的透明裁切阈值。两档共用重绘的 2048 × 2048 RGBA 图集，左侧 768 像素为树皮。

可编辑源为 [woodland_crowns.py](../../../../Scripts/Assets/Environment/Alpes/woodland_crowns.py)。在工程根目录用安装 NumPy、SciPy、Pillow 的 Python 运行 `python Scripts/Assets/Environment/Alpes/woodland_crowns.py` 同时重建 K01 和 K02 的 V02。UE 接入沿用 `/Game/RidgeRide/Environment/Field/K01`，切换时同时导入近景、远景和内嵌图集。分屏与低画质验收见[地图说明](../../../../Docs/Maps/Alpes/Alpes.md)。

[离线验证](../../../../Saved/Reports/Assets/K01/V02/Review.json)检查两档的索引、法线、UV、包围盒和图集一致性。重点复看斜坡低枝是否遮挡骑手，以及切换远景时的叶簇明暗。

## V01 · 初版

Alpes 09（TRL9）林下混植用。直立主干上保留枯枝，活枝集中在高处，树冠略向一侧偏斜。以下数据取自 V01 导出文件的静态顶点包围盒，未计入场景缩放或透明裁切。尺寸单位为米，水平跨度按 glTF 的 X、Z 顺序列出。

| 文件 | 顶点 | 三角面 | 水平跨度 | 地上高度 | 地下深度 |
| --- | ---: | ---: | --- | ---: | ---: |
| [近景 LOD0](V01/Export/SM_K01.glb) | 4,020 | 3,656 | 4.907 × 4.666 | 19.293 | 0.550 |
| [远景 LOD1](V01/Export/SM_K01_LOD1.glb) | 616 | 398 | 5.225 × 5.070 | 19.164 | 0.550 |

## 材质与摆放

两档均为单网格、单材质 `K01Tree`，嵌入同一张 2048 × 2048 RGBA 图集 `K01Tree_BaseColor`。左侧树皮，右侧四组针叶。双面 MASK，裁切阈值 0.47。导入脚本设置 LOD 屏幕尺寸为 1.0 和 0.158。

glTF 为 Y 向上，原点位于地表树干中心。将原点放在树干点位的地面高度，树根已经下埋，保持树干直立。近景胸径约 36 厘米。叶簇几何下缘约 7.36 米，枯枝会更低。当前[地图摆放](../../../../Source/RidgeRide/World/Terrain/OpenMountain.cpp)对树干随机转向并分别缩放宽度和高度，剔除终点为 530 米。[视觉实例](../../../../Source/RidgeRide/World/Environment/AlpesInstances.cpp)禁用碰撞，需单独核对模拟树干的半径和位置。

## 复建与复测

在工程根目录使用已安装 NumPy、SciPy、Pillow 的 Python。先运行 [woodland.py](../../../../Scripts/Assets/Environment/Alpes/woodland.py) 生成 K01 至 K03 的近景文件，再运行 [woodland_far.py](../../../../Scripts/Assets/Environment/Alpes/woodland_far.py) 复用近景图集生成 K01、K02 远景。仅复建远景可跳过第一步。UE 使用 [import_alpes.py](../../../../Scripts/Import/import_alpes.py) 的 `-ReliefImport`。脚本复用已存在的网格和细节档，替换同名源文件后需在编辑器中检查重导结果。

已离线校验网格、图集一致性及轮廓。后续在陡坡两侧复测根须悬空、树干擦碰、高速跨越细节档时的针叶闪烁，以及低画质双视口下的阴影和帧耗。远景树冠略宽，重点观察剪影跳变。
