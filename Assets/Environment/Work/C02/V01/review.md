# C02 · 绕行冰峰 · V01

[源场景](Source/Pinnacle.blend) · [比赛候选](Export/SM_C02_Pinnacle_LOD0.glb) · [锚点](anchors.json) · [尺寸与哈希](dimensions.json) · [预览目录](Review/)  
[20 米对照](../../C01/V01/Review/Shelf/View20m.png) · [50 米对照](../../C01/V01/Review/Shelf/View50m.png)

按 [Alpes 工作单](../../../../../Docs/Maps/Alpes/赛道环境精模清单.md)制作。偏斜主峰和次级断层形成错落剪影，低处用顶点色压暗。峰尖偏离轴心，Top 标注轴线上的代理高度。

| 检查项 | 状态 | 证据和实测 | 对当前用途的影响 |
|---|---|---|---|
| 本地尺度 | 通过 | 96 号中点为 Base。主峰高 336 cm，沿 X 宽约 184 cm。底脚埋深 23 cm。 | 以同名空节点定位 |
| 几何与材质 | 通过 | 三角数 5,508 / 1,848 / 360。1 槽，复用 C01 的 2K 不透明冰雪 | [四分之三视图](Review/Pinnacle/Quarter.png)与[近景](Review/Pinnacle/Detail.png)供外观初筛 |
| 代理对照 | 通过 | [测量图](Review/Pinnacle/ScaleProxy.png)。硬代理半径 84 cm。复测迎面、侧擦和绕行时的视觉间距。 | 仅核对离线几何 |
| 实景还原 | 缺参考 | 按程序规格和原创造型制作，缺同位置实测照片 | 暂不签实景还原 |
| UE 接入与碰撞 | 未验证 | 未改地图或碰撞。按[总表](../../README.md)检查导入、接地、净空与路线 | 暂缓赛道替换 |
| 性能与分屏 | 未验证 | 尚无 16 席位、双视口、低画质实测 | 暂缓比赛验收 |

[制作与授权说明](../../README.md)适用于本件。不透明，无裁切。 使用 UV0，BaseColor 为 sRGB，Normal 为线性 +Y，ORM 为线性遮蔽、粗糙度、金属度。
