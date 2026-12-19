# D02 · 柔性标杆 · V01

[源场景](Source/Flex.blend) · [比赛候选](Export/SM_D02_Flex_LOD0.glb) · [锚点](anchors.json) · [尺寸与哈希](dimensions.json) · [预览目录](Review/)  
[装配](../../D01/V01/Review/Ribbon/Assembly.png) · [绑点](../../D01/V01/Review/Ribbon/Tie.png)

按 [Alpes 工作单](../../../../../Docs/Maps/Alpes/赛道环境精模清单.md)制作。红色标头与白色间隔条，黑色绑带对应色带中线。

| 检查项 | 状态 | 证据和实测 | 对当前用途的影响 |
|---|---|---|---|
| 本地尺度 | 通过 | 标杆截面外径 13 cm，地上 146 cm，地下 32 cm，Tie 高 70 cm。 | 以同名空节点定位 |
| 几何与材质 | 通过 | 三角数 576 / 198 / 48。1 槽，1024² | [四分之三视图](Review/Flex/Quarter.png)与[近景](Review/Flex/Detail.png)供外观初筛 |
| 代理对照 | 通过 | [测量图](Review/Flex/ScaleProxy.png)。Tie 与 D01 两端中线的标高差为 0 cm。杆仅标示边界，不新增碰撞。 | 仅核对离线几何 |
| 实景还原 | 缺参考 | 按程序规格和原创造型制作，缺同位置实测照片 | 暂不签实景还原 |
| UE 接入与碰撞 | 未验证 | 未改地图或碰撞。按[总表](../../README.md)检查导入、接地、净空与路线 | 暂缓赛道替换 |
| 性能与分屏 | 未验证 | 尚无 16 席位、双视口、低画质实测 | 暂缓比赛验收 |

[制作与授权说明](../../README.md)适用于本件。不透明，无裁切。 使用 UV0，BaseColor 为 sRGB，Normal 为线性 +Y，ORM 为线性遮蔽、粗糙度、金属度。
