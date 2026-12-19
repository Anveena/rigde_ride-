# Traverse · 山地覆盖与坡面明暗

20 版的 [T_Glade_Masks](Textures/T_Glade_Masks.png) 由 [glade.py](../../../../Scripts/Maps/Alpes/glade.py) 生成，沿用 19 版的坐标、RGB 三通道和压缩方式。根据更新后的 N11、N14 及保留的 N12、N13 实例重新计算 Alpha，混合草丛周围的低矮地被。19 版原图继续保留。

19 版的 [T_Habitat_Masks](Textures/T_Habitat_Masks.png) 由 [habitat.py](../../../../Scripts/Maps/Alpes/habitat.py) 生成。采用与路肩遮罩相同的原点、轴向和像素间距，覆盖 3584 米见方的中下部山坡。4096 × 4096 的线性 RGBA 图按 TC_MASKS 导入。红色表示蕨类和灌木适生程度，绿色表示草甸适生程度，蓝色近似林冠覆盖。Alpha 根据实际保留下来的禾草、白花、蕨丛和越橘中心生成，用于在单株外围铺开低矮地被。林冠取自原始树位的两种尺度平滑，坡向与凹凸只用于估算水分和光照。此图没有实测生态数据，也不改变物理地面。地表和五种已有低矮植被共用该图，最后八个像素逐渐恢复原材质。

18 版通过 [humus_surface.py](../../../../Scripts/Maps/Alpes/humus_surface.py) 生成 4 米周期的腐殖土[底色](Textures/T_Humus_BaseColor.png)、[法线](Textures/T_Humus_Normal.png)和[高度、苔藓、粗糙度遮罩](Textures/T_Humus_Masks.png)。三者分辨率均为 2048 × 2048。纹理中的微小起伏只控制明暗和混合。

[T_Shoulder_Masks](Textures/T_Shoulder_Masks.png) 由 [road_banks.py](../../../../Scripts/Maps/Alpes/road_banks.py) 按地图坐标单独烘焙。灰度图左上像素对应世界坐标 (896, −3136) 米，向右为 +X，向下为 +Y，每像素 0.875 米。全白下沉 4.7 厘米，黑色保持不动。UE 以线性 G8 读取第零级，边缘钳制。路肩网格、草根和地表材质使用同一份位移数据。美术位移不影响碰撞。

17 版用 [fissures.py](../../../../Scripts/Maps/Alpes/fissures.py) 生成 [裂隙遮罩](Textures/T_Fissure_Masks.png) 和 [法线](Textures/T_Fissure_Normal.png)，每张 2048 × 2048 像素，覆盖 6.4 × 6.4 米。遮罩 R 为分叉裂隙和松散边沿，G 为砾石和土粒的亮度变化，B 为粗糙度调制。法线由同一毫米高度场取周期差分。材质沿世界 Y、负 X 轴采样，两张新图和 16 米风化图跨地块连续。雪层覆盖时关闭裂隙，草皮与积湿处降低裂隙权重。视觉层不改变骑行网格。

16 版增加一对 2048 × 2048 周期贴图。[遮罩](Textures/T_Weather_Masks.png) 的 R、G、B 通道分别表示碎石与裂纹、积湿程度和风吹雪纹。[切线空间法线](Textures/T_Weather_Normal.png) 来自同一组高度场。使用 [weathering.py](../../../../Scripts/Maps/Alpes/weathering.py) 生成，按 [地图说明](../../../../Docs/Maps/Alpes/Alpes.md) 导入。M_TraverseGrass 在本版改由 import_alpes_woodland.py 重建。

[T_Basin_BaseColor](Textures/T_Basin_BaseColor.png) 是一张 4096 × 4096 的地表调色权重图，覆盖 14,112 米 × 10,584 米，贴图中心对应 UE 世界原点。项目材质 M_Traverse 使用世界坐标采样，压实磨痕和沥青区域降低调色权重。

[生成脚本](../../../../Scripts/Maps/Alpes/traverse_surface.py)读取项目现有的 Alpes.bin 和 region.jpg。高程网格提供八方向地形遮蔽、坡度及沟谷起伏。区域参考图提供林地、裸岩和高反射地表的粗略分布。数据源与坐标见 [IGN France / Géoplateforme 本地来源记录](../../../../Saved/Maps/Alpes/MountainSources.json)。权重仅服务渲染，接触面高度与阻力由地图数据决定。

林下地被沿用 J01 的网格和图集，在本版实例上单独指定 M_TraverseGrass。通过减少直射光贡献和略微提亮遮阴面，减轻草簇在两档阴影画质下的亮度跳变。使用 [import_traverse_grass.py](../../../../Scripts/Import/import_traverse_grass.py) 重建，不改变旧版共享材质。

[Alpes 制作依赖与接地核对](../../../../Docs/Maps/Alpes/Alpes.md)

## 15 版山谷与近景地表

| 贴图与脚本 | 尺度和用途 |
|---|---|
| [林下底色](Textures/T_Duff_BaseColor.png) · [法线](Textures/T_Duff_Normal.png) · [生成](../../../../Scripts/Maps/Alpes/forest_duff.py) | 2048 × 2048，四米见方。松针、细根、枯叶和木片混入林地底土，轮迹使用原有压实土 |
| [草甸底色](Textures/T_Sward_BaseColor.png) · [法线](Textures/T_Sward_Normal.png) · [生成](../../../../Scripts/Maps/Alpes/sward_surface.py) | 2048 × 2048，四米见方。草甸细草、倒伏草茎和阔叶填补网格草簇之间的地表 |
| [山谷底色](Textures/T_Valley_BaseColor.png) · [生成](../../../../Scripts/Maps/Alpes/valley_cover.py) | 4096 × 4096，沿用 14,112 × 10,584 米的全山坐标。依据坡度、汇水、坡脚堆积及区域植被估计区分裸岩、林带和高山草地 |

两张法线沿用 Loam 的坐标和 UE 压缩设置。山谷底色在相机外 98 至 354 米逐渐混入，磨损路线和铺装降低远景覆盖权重。林下补光只在近处林地生效，随距离和积雪覆盖淡出。植被的图集沿用 14 版。[导入与试骑](../../../../Docs/Maps/Alpes/Alpes.md)

## 13 版林冠与岩壁

[烘焙脚本](../../../../Scripts/Maps/Alpes/grove_surface.py)从 Rush 的高程、树点和障碍线段生成两张线性 RGB 遮罩。[地表导入](../../../../Scripts/Import/import_alpes_snow.py)使用 `-GroveImport`，在 M_Traverse 中按世界坐标采样。

| 贴图 | 覆盖范围 | 通道 |
|---|---|---|
| [T_Spur_Masks](Textures/T_Spur_Masks.png) · 4096 × 4096 | 与 T_Basin_BaseColor 相同，两个坐标轴反向 | R 记录固定日照下山体的遮挡，G 记录露岩范围，B 记录岩层起伏 |
| [T_Grounding_Masks](Textures/T_Grounding_Masks.png) · 8192 × 4096 | X 从 −3584 到 5632 米，Y 从 −3328 到 768 米 | R 记录障碍底部的接触暗部，G 记录林下覆盖，B 记录外缘翻土 |

按 36,047 个静态树点估算林下覆盖，运行时生成或裁掉的树与它不会逐棵对应。227 条障碍记录按长度和高度铺开，排除绳子和栅栏。山体遮光按偏航 −11°、俯仰 −34° 烘焙，更换主光方向时需要重算。

[树冠](../../../../Scripts/Import/import_alpes_canopy.py)在原有树叶图集上加入单株色差。[草丛](../../../../Scripts/Import/import_alpes_verge.py)按区域改变干湿色和根部亮度。[岩壁与根盘](../../../../Scripts/Import/import_alpes_crags.py)让 A02 根盘混入林下土色，J09 与 G02 混入岩层变化。仅 K07 至 K09 的装饰远山增加最大 ±12 米的顶点竖向偏移，可骑地形沿用 12 版设置。

## 12 版山体和路面

这组素材由地图脚本烘焙。用 `-StrataImport` 在同一地图材质 M_Traverse 中接入，旧版已打包的资源保持原样。需要重新生成 10 或 11 版材质时使用 `-TraverseImport`。

| 素材 | 范围 | 用途 |
|---|---|---|
| T_RidgeBasin_BaseColor | 4096 × 4096，整山 | 根据已有高程和地表分类推算沟谷、山脊、坡脚沉积和残雪的颜色 |
| T_RidgeShape_Masks | 1009 × 757，每格 14 米 | 红通道控制远山顶点的垂直偏移，绿通道控制裸岩，蓝通道控制雪沟明暗 |
| T_Firn | 4 米见方 | 沿路向的压雪纹、雪粒、冰面擦痕和法线 |
| T_Shale | 4 米见方 | 近景页岩、裂隙和细砾，远处增加大尺度岩床的比例 |
| T_Loam | 4 米见方 | 沿林道的压实土面、磨痕和散落细石 |

红通道的中性值为 128。山体偏移从距相机 220 米开始生效，到 600 米达到全量。沿主路留出不受偏移影响的区域。地表图使用线性遮罩和切线空间法线，法线贴图绿色通道不翻转。此处的坡脚沉积和雪层分布是视觉推算，未使用实拍画面投射到地面。
