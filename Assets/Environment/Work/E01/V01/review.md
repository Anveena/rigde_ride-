# E01 · 压雪、松雪与车辙 · V01

[源场景](Source/Packed.blend) · [比赛候选](Export/SM_E01_Packed_LOD0.glb) · [锚点](anchors.json) · [尺寸与哈希](dimensions.json) · [预览目录](Review/)  
[高度范围](Textures/height_mm.json) · [松雪](Review/Powder/Repeat.png) · [压纹](Review/Groom/Repeat.png) · [车辙](Review/Rut/Repeat.png)

按 [Alpes 工作单](../../../../../Docs/Maps/Alpes/赛道环境精模清单.md)制作。程序生成周期噪声、风蚀边和纵向压纹。Height 为 8 位线性灰度，0 与 255 对应各自的毫米范围，凹凸只参与着色。

| 检查项 | 状态 | 证据和实测 | 对当前用途的影响 |
|---|---|---|---|
| 本地尺度 | 通过 | Packed 和 Powder 各 400×400 cm。Groom 和 Rut 各 100×400 cm，长轴沿 Y。平面高差为 0。 | 以同名空节点定位 |
| 几何与材质 | 通过 | 三角数 每平面 2，沿用同一几何。每块 1 槽，2K BaseColor、Normal、ORM、Height | [四分之三视图](Review/Packed/Quarter.png)与[近景](Review/Packed/Detail.png)供外观初筛 |
| 代理对照 | 通过 | [测量图](Review/Packed/ScaleProxy.png)。四种平面均交付 3×3 平铺图。车辙只沿路段局部使用，连续横向重复会形成等距平行纹。 | 仅核对离线几何 |
| 实景还原 | 缺参考 | 按程序规格和原创造型制作，缺同位置实测照片 | 暂不签实景还原 |
| UE 接入与碰撞 | 未验证 | 未改地图或碰撞。按[总表](../../README.md)检查导入、接地、净空与路线 | 暂缓赛道替换 |
| 性能与分屏 | 未验证 | 尚无 16 席位、双视口、低画质实测 | 暂缓比赛验收 |

[制作与授权说明](../../README.md)适用于本件。不透明，无裁切。 使用 UV0，BaseColor 为 sRGB，Normal 为线性 +Y，ORM 为线性遮蔽、粗糙度、金属度。
