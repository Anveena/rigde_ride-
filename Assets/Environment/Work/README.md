# Alpes 环境首件 · V01

以下为首件制作记录。现行接入状态和跨图复用见[共享环境资产库](../../../Docs/Art/环境资产库.md)。

[清单](../../../Docs/Maps/Alpes/赛道环境精模清单.md) · [点位](../../Maps/Alpes/Placement/Placement.csv) · [制作脚本](../../../Scripts/Assets/Environment/Alpes/)  
2026-12-12，SnowLine 04，点位表 CRC 字段 3f292a33。仅用于单件和装配评审，暂缓 UE 比赛替换。

先看 [L272 来车方向](A02/V01/Review/Loam/Approach.png)、[云杉四档](B01/V01/Review/Race/Levels.png)、[冰岩 20 米](C01/V01/Review/Shelf/View20m.png)、[T01 装配](D01/V01/Review/Ribbon/Assembly.png) 和 [压雪掠射光](E01/V01/Review/Packed/Quarter.png)。可在 Blender 直接打开 [L272](A02/V01/Source/L272.blend) 和 [T01](D01/V01/Source/T01.blend)。

| 首件与评审 | LOD0 | 三角数，近至远 | 单件 |
|---|---|---|---|
| [A01 · 带皮倒木](A01/V01/review.md) | [Bark](A01/V01/Export/SM_A01_Bark_LOD0.glb) | 8,584 / 2,848 / 502 | [预览](A01/V01/Review/Bark/Quarter.png) |
| [A02 · 湿泥根盘](A02/V01/review.md) | [Loam](A02/V01/Export/SM_A02_Loam_LOD0.glb) | 11,836 / 3,888 / 672 | [预览](A02/V01/Review/Loam/Quarter.png) |
| [B01 · 比赛云杉](B01/V01/review.md) | [Race](B01/V01/Export/SM_B01_Race_LOD0.glb) | 7,880 / 1,992 / 300 / 4 | [预览](B01/V01/Review/Race/Quarter.png) |
| [C01 · 可跳裂冰](C01/V01/review.md) | [Shelf](C01/V01/Export/SM_C01_Shelf_LOD0.glb) | 2,912 / 960 / 200 | [预览](C01/V01/Review/Shelf/Quarter.png) |
| [C02 · 绕行冰峰](C02/V01/review.md) | [Pinnacle](C02/V01/Export/SM_C02_Pinnacle_LOD0.glb) | 5,508 / 1,848 / 360 | [预览](C02/V01/Review/Pinnacle/Quarter.png) |
| [D01 · 红白赛事带](D01/V01/review.md) | [Ribbon](D01/V01/Export/SM_D01_Ribbon_LOD0.glb) | 80 / 40 / 4 | [预览](D01/V01/Review/Ribbon/Quarter.png) |
| [D02 · 柔性标杆](D02/V01/review.md) | [Flex](D02/V01/Export/SM_D02_Flex_LOD0.glb) | 576 / 198 / 48 | [预览](D02/V01/Review/Flex/Quarter.png) |
| [E01 · 压雪、松雪与车辙](E01/V01/review.md) | [Packed](E01/V01/Export/SM_E01_Packed_LOD0.glb) | 每平面 2，沿用同一几何 | [预览](E01/V01/Review/Packed/Quarter.png) |

E01 另附 [松雪](E01/V01/Export/SM_E01_Powder_LOD0.glb)、[顺行压纹](E01/V01/Export/SM_E01_Groom_LOD0.glb)与[浅车辙](E01/V01/Export/SM_E01_Rut_LOD0.glb)。[缆车](F01/V01/review.md)与[村落](F02/V01/review.md)只记录参考和置信度。首件通过后再扩变体。A03 断桩是 A 组下一件 P0。

## 使用和取证

- GLB 为米制，节点无缩放。锚点表为 UE 局部厘米，+X 沿段，+Y 向右，+Z 向上。对应 GLB 坐标为 (X,Z,Y)/100。Blender 导入后为 (X,-Y,Z)/100。导入 UE 后复测轴向、手性、端点和贴地。禁用视觉网格自动碰撞，保留原判定。
- 文件夹内的 Source 为可编辑 Blender 场景，Export 为独立 GLB，Textures 为纹理输出。每个 GLB 嵌入所用纹理。共用树皮与冰材质的源图分别在 A01 和 C01。引擎侧按名称复用，避免每级 LOD 重复导入。UV0 用于着色，无烘焙光照 UV1。法线贴图为 OpenGL +Y，目标材质若使用 DirectX 约定，导入时翻转一次绿色通道。
- Review 下每件含独立的 Side、Quarter、Rear、Crown 四张 3840×2160 正交图，另有 Detail、ScaleProxy 和 render.json。投影图用青色表示三角面投影，金色表示锚点与地线，珊瑚色表示有判定时的程序轮廓。针叶卡投影包含透明区。尺寸按实际顶点取包围盒，包含埋地和装饰。
- A02、B01、C01、D01 的 View5m、View20m、View50m 为单视口离线对照，1440×1080，水平视场 84°，机位高 1.55 米。近距图可局部出画。冰岩并排仅比较轮廓，背景不代表雪坡。Levels 为同场比例对照，不代表运行时切换距离。
- 地图组复测同一坡面上的正撞、侧擦、起跳、净空、落地、双人并行及 5、20、50 米跟车视距。检查低画质下的枝叶遮挡、冰雪对比、绳顶、贴图重复与动态闪烁。16 席位和双视口的帧时间、模拟步耗时、碰撞及 UE 材质均未验证。

## 来源和复现

本批几何与程序材质为项目自制。B01 复用项目 [Foliage01](../Vegetation/Foliage01/Export/Foliage01.glb) 的针叶图集及[生成器](../../../Scripts/Assets/Environment/foliage01.py)的枝层设计，保留原文件。外部资料仅作 F 组定位参考，没有引入外部美术资产。

在项目根用 Python 3.13、NumPy、Pillow、opencv-python-headless 和 Blender 5.3.1 运行。下列命令会重建 V01 输出并覆盖同名源场景，手工修改请另存版本。渲染使用 NVIDIA OptiX。Khronos glTF Validator 2.0.0-dev.3.10 独立校验本批 GLB，空节点为锚点。

```powershell
$src = 'Scripts/Assets/Environment/Alpes'
python "$src/surfaces.py"
python "$src/forest.py"
python "$src/glacier.py"
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P "$src/review.py" -- A01 A02 B01 C01 C02 D01 D02 E01
python "$src/distance.py"
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P "$src/sightlines.py" --
python "$src/verify.py" --full
```

