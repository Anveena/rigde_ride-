# A02 · 湿泥根盘 · V01

[源场景](Source/Loam.blend) · [比赛候选](Export/SM_A02_Loam_LOD0.glb) · [锚点](anchors.json) · [尺寸与哈希](dimensions.json) · [预览目录](Review/)  
[L272 场景](Source/L272.blend) · [来车](Review/Loam/Approach.png) · [接缝](Review/Loam/Joint.png) · [梢端](Review/Loam/AroundTip.png)

按 [Alpes 工作单](../../../../../Docs/Maps/Alpes/赛道环境精模清单.md)制作。主根从树干接口向外辐射并穿入泥芯。上坡看接缝，背面看根须，梢端看绕行空间。

| 检查项 | 状态 | 证据和实测 | 对当前用途的影响 |
|---|---|---|---|
| 本地尺度 | 通过 | 271 号中点为 Base。顶高 245 cm，根须总宽 268.21 cm。LogGround 在局部 (45.00, 0.38, 1.36) cm。 | 以同名空节点定位 |
| 几何与材质 | 通过 | 三角数 11,836 / 3,888 / 672。2 槽，2K 湿泥与 A01 树皮 | [四分之三视图](Review/Loam/Quarter.png)与[近景](Review/Loam/Detail.png)供外观初筛 |
| 代理对照 | 通过 | [测量图](Review/Loam/ScaleProxy.png)。接点换算到 272 号起点误差小于 0.01 cm。硬代理半径 94 cm，根须外展不应新增阻挡。 | 仅核对离线几何 |
| 实景还原 | 缺参考 | 按程序规格和原创造型制作，缺同位置实测照片 | 暂不签实景还原 |
| UE 接入与碰撞 | 未验证 | 未改地图或碰撞。按[总表](../../README.md)检查导入、接地、净空与路线 | 暂缓赛道替换 |
| 性能与分屏 | 未验证 | 尚无 16 席位、双视口、低画质实测 | 暂缓比赛验收 |

[制作与授权说明](../../README.md)适用于本件。不透明，无裁切。 使用 UV0，BaseColor 为 sRGB，Normal 为线性 +Y，ORM 为线性遮蔽、粗糙度、金属度。
