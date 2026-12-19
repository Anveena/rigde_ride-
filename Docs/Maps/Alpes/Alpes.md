# Alpes

> 技术设计 · 生效 · Alpes

[场地数据](../../../Assets/Maps/Alpes/World.json) · [统一启动](../../Engineering/运行参数.md) · [模型规格](赛道环境精模清单.md)

当前为 Cutbank 关卡，主参考线由 2,083 个引导点组成，水平折线长约 10.34 km，六个命名起点。使用 `--scene Alpes --spawn Glacier --quick_start 1` 从冰川起步。兼容回归核对单人跟线、双人开局、坡面读路和附加接地。跟线结束不能证明完整赛事已通过。

[World.json](../../../Assets/Maps/Alpes/World.json) 维护起点、海拔基准、地表分区与光雾。[环境布置](../../../Assets/Maps/Alpes/Placement/Environment.json)维护季节、气候、群落、地标与路线区间。模型和通用纹理出自[共享环境资产库](../../Art/环境资产库.md)。村落、林地、索道和附加碰撞随统一构建生成 Alpes.field，需和对应路线及接地层一起使用。

当前重建仍需 Rush 地形、Traverse 制作源、环境模型和分层生成脚本。导入光照和组装实例要使用 `-CutbankImport`。前一批的材质、散布和路肩生成步骤仍为后续批次提供数据。不要按历史版本名批量删除源文件。

路线物件以 Rush 数据为准。[样件和运行数据的区别](赛道环境精模清单.md#看懂尺寸)列出两份数据的来源和校验值。

## 当前接地数据

统一场景入口加载 Cutbank 可见网格、Rush 的地形和障碍、[附加接地层](../../../Assets/Maps/Alpes/Terrain/Export/Cutbank.contact)。15 块路肩的三角面已参与车辆接地。装饰实例仍按各自碰撞数据处理，未给草叶和碎石逐件增加实体。

更新路肩源网格时，运行 [export_contact.py](../../../Scripts/Maps/Alpes/export_contact.py) 读取 Saved/Temp/AlpesCutbank 中的 banks.json 和对应的 15 个 GLB，输出 RCL1。使用标准 Python 库即可。每格 87.5 厘米，划分 9×9 个小格，以两个独立的三角面掩码保存覆盖范围。运行时使用绝对高度和原始对角线，埋在基底以下的部分不降低地面。更换主地形时先同步重新生成路肩、可见关卡与接地层，再更新导出器中审核过的源 CRC 及验收点。不得仅替换校验值。

## 地理数据与模型

来源为 IGN France [Géoplateforme](https://data.geopf.fr/wms-r/wms?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetCapabilities) 的 RGE ALTI、LiDAR HD MNT、ORTHOIMAGERY.ORTHOPHOTOS。获取日期为 2026-12-12，各图层采集年份可能不同。请求参数及 SHA-256 见 [Sources.json](../../../Saved/Maps/Alpes/Sources.json)。影像仅用于研究对照及 GLB 查看，游戏试骑包只使用地面高度。正式发行前复核数据版本与署名要求。

| 范围 | 顶点数 | 间距 | UE Landscape XYZ 缩放 | Z 原点 cm | R16 回读最大误差 |
| --- | --- | --- | --- | --- | --- |
| [区域模型](../../../Saved/Maps/Alpes/LesDeuxAlpes.glb) · [高度图](../../../Saved/Maps/Alpes/LesDeuxAlpes.r16) | 1009 × 757 | 14 m | 1400, 1400, 640 | 220000 | 2.02 cm 以内 |

R16 使用小端无符号整数，首行在北，列向东，行向南。每节 63 个四边形、每组件 2×2 节。回读误差只衡量编码损失。GLB 单位为米，X 东、Y 海拔、Z 南，各自水平居中。区域网格有 1,524,096 个三角形。对照模型保留航拍时的树冠与投影，几何只表示地面。
