# K08 · 裸岩陡崖与残雪

## V02 · Alpes 15 远景崖壁

[V02 模型](V02/Export/SM_K08.glb) · [制作脚本](../../../../Scripts/Assets/Environment/Alpes/massif.py) · [离线网格检查](../../../../Saved/Reports/Assets/K08/V02/Geometry.json)

保留主峰和次峰的高差，细化峰顶、断裂带和侧向支脊。深色岩壁突出，陡坡上的残雪集中在沟槽。本版沿用下方 V01 的坐标、尺寸和数据来源，在同一高程截面上叠加不同尺度的裂隙。地表 312 × 156 格，含封底 98,280 个三角面、50,078 个顶点。每件只用一个不透明材质槽 `M_K08` 和一张内嵌的 2048 × 1024 RGB PNG `T_K08_BaseColor`。大于局部基准高程的像素平均积雪权重约为 1.07%，只描述美术设定。

在工程根目录运行 `python -B Scripts/Assets/Environment/Alpes/massif.py K08`。所需环境与本页 V01 一致。UE 目标为 `/Game/RidgeRide/Environment/Field/K08`，切换网格时一同更新贴图，试骑包与接入情况见[地图说明](../../../../Docs/Maps/Alpes/Alpes.md)。地形件只用作远景，无骑行碰撞。

## V01 · 旧版远景

[查看模型](V01/Export/SM_K08.glb) · [制作脚本](../../../../Scripts/Assets/Environment/Alpes/horizon.py) · [地图接入说明](../../../../Docs/Maps/Alpes/Alpes.md)

沿南侧冰斗斜穿分水岭，主峰接近中央，崖面以灰褐岩层为主，局部凹槽保留残雪。用于 Alpes 09 版远景，**非原位测绘**。山峰位置、轮廓、高程和积雪经过调整，不能据此推断录像中实际山峰的坐标、海拔或当日雪况。

## V01 原始规格

| 项目 | 未缩放 GLB |
| --- | --- |
| 范围 | 长 8,000 米，深 4,000 米。相对局部原点，底面低 1,500 米，峰顶高 1,450 米 |
| 坐标 | glTF 米制，X 沿山脊，+Y 向上，+Z 为主要观看面。原点在水平投影中心，位于底面之上 |
| 网格 | 地表 224 × 108 格，含封底共 49,048 个三角面，24,526 个不同位置，含接缝拆分后 25,190 个顶点 |
| 材质 | 单槽不透明 `M_K08`，内嵌 2,048 × 1,024 PNG `T_K08_BaseColor`，粗糙度 0.92 |
| 雪层 | 局部高度大于零的纹理采样点，混合权重均值为 6.2%。该值仅描述程序着色，不代表实测积雪面积 |

## 来源与使用限制

基础高程来自 IGN France / Géoplateforme 的 RGE ALTI。项目于 2026-12-12 获取数据，使用 Lambert-93（EPSG:2154）坐标系，区域网格为 1,009 × 757 点，间距 14 米。原始请求、覆盖范围及 SHA-256 见本地 [MountainSources.json](../../../../Saved/Maps/Alpes/MountainSources.json)。发布前应核对数据版本、使用条件和署名要求。

生成器只读取 [Alpes.bin](../../../../Saved/Maps/Alpes/Alpes.bin) 中相对海拔 2,000 米基准的区域高程，沿曲线取样，调整山脊起伏、冲沟和坡脚，再按坡度与凹凸度生成岩层、植被和融雪颜色。贴图没有截取录像或正射影像。山组入场后会另外平移、旋转和缩放。

[AddSkyline](../../../../Source/RidgeRide/World/Environment/AlpesInstances.cpp) 在 09 版布置 5 个实例，关闭碰撞与投影，最远裁剪距离为 28 公里。放在主雪峰两翼，转动山组使坡脚相接、峰顶错开。避免将相同的主峰轮廓连续并排。封底及侧缘供远景遮挡使用，需留在可骑区域之外，不用于地形采样或近景骑行。

## 复建既有导出物

在工程根目录使用装有 NumPy、SciPy、Pillow 的 Python。若本地缺少整山底图，按[地图说明](../../../../Docs/Maps/Alpes/Alpes.md)先复建 `Saved/Maps/Alpes/Alpes.bin` 与来源记录。共用网格模块也需要项目中的[摆放表](../../../Maps/Alpes/Placement/Placement.csv)。以下命令只重建 K08，会覆盖本目录的 V01 导出物。

```powershell
python -B Scripts/Assets/Environment/Alpes/horizon.py K08
```

脚本检查底图版本及校验值、网格闭合和法线。重导同名模型与贴图后，从冰川、碎石坡、草甸和村口检查山脊衔接、坡脚遮挡和低画质远景。
