# B01 · 比赛云杉 · V01

[源场景](Source/Race.blend) · [比赛候选](Export/SM_B01_Race_LOD0.glb) · [锚点](anchors.json) · [尺寸与哈希](dimensions.json) · [预览目录](Review/)  
[四档对照](Review/Race/Levels.png) · [20 米](Review/Race/View20m.png) · [远景十字卡](Export/SM_B01_Race_LOD3.glb)

按 [Alpes 工作单](../../../../../Docs/Maps/Alpes/赛道环境精模清单.md)制作。从[项目原件](../../../Vegetation/Foliage01/Export/Foliage01.glb)提取针叶图集，沿用原作的分层螺旋枝序，重新生成树干与枝卡，去掉球果。以本版 LOD0 烘出远景树冠。

| 检查项 | 状态 | 证据和实测 | 对当前用途的影响 |
|---|---|---|---|
| 本地尺度 | 通过 | 轴心直立。干径 36 cm，埋深 65 cm，直干至 650 cm。主梢 1260 cm，LOD0 含针叶实高 1261.20 cm，冠宽约 439 cm。 | 以同名空节点定位 |
| 几何与材质 | 通过 | 三角数 7,880 / 1,992 / 300 / 4。近中景 2 槽，树皮 2K，原针叶图集 1024×512。远景树冠 1024×2048，最后一级 1 槽 | [四分之三视图](Review/Race/Quarter.png)与[近景](Review/Race/Detail.png)供外观初筛 |
| 代理对照 | 通过 | [测量图](Review/Race/ScaleProxy.png)。保留半径 18 cm 树干轴。LOD1 枝簇更宽，LOD2 冠内较暗。相邻级仍可见密度差，需在整林检查切换、遮挡和闪烁。未绑定风动。 | 仅核对离线几何 |
| 实景还原 | 缺参考 | 按程序规格和原创造型制作，缺同位置实测照片 | 暂不签实景还原 |
| UE 接入与碰撞 | 未验证 | 未改地图或碰撞。按[总表](../../README.md)检查导入、接地、净空与路线 | 暂缓赛道替换 |
| 性能与分屏 | 未验证 | 尚无 16 席位、双视口、低画质实测 | 暂缓比赛验收 |

[制作与授权说明](../../README.md)适用于本件。针叶和树冠采用双面 MASK，阈值 0.38，树干不透明。 使用 UV0，BaseColor 为 sRGB，Normal 为线性 +Y，ORM 为线性遮蔽、粗糙度、金属度。
