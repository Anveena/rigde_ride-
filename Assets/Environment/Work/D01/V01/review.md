# D01 · 红白赛事带 · V01

[源场景](Source/Ribbon.blend) · [比赛候选](Export/SM_D01_Ribbon_LOD0.glb) · [锚点](anchors.json) · [尺寸与哈希](dimensions.json) · [预览目录](Review/)  
[T01 场景](Source/T01.blend) · [全组](Review/Ribbon/Assembly.png) · [绑点](Review/Ribbon/Tie.png)

按 [Alpes 工作单](../../../../../Docs/Maps/Alpes/赛道环境精模清单.md)制作。红白各占半段。T01 装配按各段水平长缩放 X，按归一化长度给 Z 叠加高差。杆件独立直立。

| 检查项 | 状态 | 证据和实测 | 对当前用途的影响 |
|---|---|---|---|
| 本地尺度 | 通过 | 模板水平长 100 cm，带宽 18 cm，端点上缘 79 cm，中部下垂 1.65 cm。T01 共 8 段，累计下降 178.40 cm。 | 以同名空节点定位 |
| 几何与材质 | 通过 | 三角数 80 / 40 / 4。1 槽，512²，双面 | [四分之三视图](Review/Ribbon/Quarter.png)与[近景](Review/Ribbon/Detail.png)供外观初筛 |
| 代理对照 | 通过 | [测量图](Review/Ribbon/ScaleProxy.png)。相邻端点在局部坐标连续，接缝间隙小于 0.01 cm。程序按 79 cm 上缘和半径 22 cm 检查。 | 仅核对离线几何 |
| 实景还原 | 缺参考 | 按程序规格和原创造型制作，缺同位置实测照片 | 暂不签实景还原 |
| UE 接入与碰撞 | 未验证 | 未改地图或碰撞。按[总表](../../README.md)检查导入、接地、净空与路线 | 暂缓赛道替换 |
| 性能与分屏 | 未验证 | 尚无 16 席位、双视口、低画质实测 | 暂缓比赛验收 |

[制作与授权说明](../../README.md)适用于本件。不透明，无裁切。 使用 UV0，BaseColor 为 sRGB，Normal 为线性 +Y，ORM 为线性遮蔽、粗糙度、金属度。
