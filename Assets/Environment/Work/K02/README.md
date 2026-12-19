# K02 · 不规则阔叶树

## V02 · Alpes 14 试骑

白桦在距地面约四米处向五个方向分叉。每根主枝带七组上扬的侧枝，枝梢垂挂，外缘有折叠叶片与叶脉。远景简化细枝，保留五根主枝和叶组端点。

| 导出文件 | 顶点 | 三角面 | 水平跨度（米） | 地上高度（米） |
| --- | ---: | ---: | --- | ---: |
| [近景 LOD0](V02/Export/SM_K02.glb) | 5468 | 4936 | 6.748 × 7.829 | 11.082 |
| [远景 LOD1](V02/Export/SM_K02_LOD1.glb) | 663 | 390 | 7.037 × 7.890 | 10.871 |

地表树干中心作为原点，glTF 米制 Y 向上。两档下埋 0.55 米，近景最低叶簇约 4.01 米，实际高度随地图实例缩放。沿用 `K02Tree` 单材质和 0.47 的透明裁切阈值。两档共用重绘的 2048 × 2048 RGBA 图集，左侧 768 像素为树皮。

可编辑源为 [woodland_crowns.py](../../../../Scripts/Assets/Environment/Alpes/woodland_crowns.py)。在工程根目录用安装 NumPy、SciPy、Pillow 的 Python 运行 `python Scripts/Assets/Environment/Alpes/woodland_crowns.py` 同时重建 K01 和 K02 的 V02。UE 接入沿用 `/Game/RidgeRide/Environment/Field/K02`，切换时同时导入近景、远景和内嵌图集。分屏与低画质验收见[地图说明](../../../../Docs/Maps/Alpes/Alpes.md)。

[离线验证](../../../../Saved/Reports/Assets/K02/V02/Review.json)检查两档的索引、法线、UV、包围盒和图集一致性。重点复看斜坡低枝是否遮挡骑手，以及切换远景时的叶簇明暗。

## V01 · 初版

Alpes 09（TRL9）林缘和林间混植用。主干近地段居中，上部分叉成高低错落的枝干。以下数据为 V01 导出文件的未缩放顶点包围盒，包含透明叶片边缘。尺寸单位为米，水平跨度按 glTF 的 X、Z 顺序列出。

| 文件 | 顶点 | 三角面 | 水平跨度 | 地上高度 | 地下深度 |
| --- | ---: | ---: | --- | ---: | ---: |
| [近景 LOD0](V01/Export/SM_K02.glb) | 4,266 | 3,754 | 6.858 × 7.373 | 11.976 | 0.550 |
| [远景 LOD1](V01/Export/SM_K02_LOD1.glb) | 671 | 397 | 7.378 × 7.947 | 12.322 | 0.550 |

## 材质与摆放

两档均为单网格、单材质 `K02Tree`，共用嵌入的 2048 × 2048 RGBA 图集 `K02Tree_BaseColor`。树皮与四组阔叶占用不同 UV 区域。双面 MASK，裁切阈值 0.47。导入脚本设置 LOD 屏幕尺寸为 1.0 和 0.158。

glTF 为 Y 向上。将原点对齐地表树干中心，枝干竖直生长，根部已留 55 厘米埋深。近景胸径约 36 厘米，叶簇几何下缘约 3.62 米。[地图摆放](../../../../Source/RidgeRide/World/Terrain/OpenMountain.cpp)会改变高度、宽度和朝向，剔除终点为 500 米。分叉偏向一侧，近弯道需按实际缩放和相机位置检查低枝净空。[视觉实例](../../../../Source/RidgeRide/World/Environment/AlpesInstances.cpp)不参与碰撞。

## 复建与复测

在工程根目录用安装 NumPy、SciPy、Pillow 的 Python 依次运行 [woodland.py](../../../../Scripts/Assets/Environment/Alpes/woodland.py) 和 [woodland_far.py](../../../../Scripts/Assets/Environment/Alpes/woodland_far.py)。前者重建 K01 至 K03 近景，后者只读近景图集、重建 K01 和 K02 远景。UE 使用 [import_alpes.py](../../../../Scripts/Import/import_alpes.py) 的 `-ReliefImport`。同名网格与已有细节档会复用，更新源文件后需核对编辑器里的重导结果。

已离线检查几何、图集一致性及轮廓。远景冠幅增加约半米，后续需复测双视口中切档时的枝叶跳变、背光亮斑、弯内遮挡和低画质帧耗。另查陡坡根部接地、树干与碰撞半径是否吻合。
