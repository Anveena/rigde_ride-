---
name: ridge-contact-qa
description: 验证 RidgeRide 物件复用、软阻力、路肩、分层支撑、碰撞矩阵和接触索引时使用。
---

# RidgeRide 物件与接触验证

先核对[物件定义与接地](../../../Docs/Engineering/Architecture/世界物件和接触.md)和[场景规范](../../../Docs/Engineering/场景规范.md)。按规则持锁，$py 使用引擎 Python，$pkg 为匹配的完整包，$out 为本次新报告根目录。先验证制作源，涉及运动再按[玩法验证](../ridge-playtest/SKILL.md)跑跨场地、完整套件和固定步对照。

## 按问题选测试

```powershell
& $py -I -B Scripts/Validation/test_world_objects.py
if ($LASTEXITCODE) { throw 'Invalid definitions' }
& $py -I -B Scripts/Validation/test_world_objects.py $pkg "$out/Objects"
if ($LASTEXITCODE) { throw 'Visual isolation failed' }
& $py -I -B Scripts/Validation/test_object_lab.py $pkg "$out/Lab"
if ($LASTEXITCODE) { throw 'Contact matrix failed' }
& $py -I -B Scripts/Validation/test_object_views.py $pkg "$out/Views"
if ($LASTEXITCODE) { throw 'View check failed' }
```

矩阵可追加 `--object <已登记ID>`，保留默认和失败用例。按实例定位，不用模型名推断运动结果。核对 [CollisionLab](../../../Docs/Maps/CollisionLab/CollisionLab.md) 十个起点、薄壁、跳跃、软区、上下层、重试、两席显示和实际接触位置。

| 单项改变 | 应验证的结果 |
| --- | --- |
| 删除或替换显示 | 同一初态和输入逐步比较，接触、落点与模拟结果一致 |
| 替换接触形状或局部偏移 | 命中区域和支撑高度随几何变化，显示与材质不变 |
| 替换物理属性 | 阻力、抓地和载荷按属性变化，形状、用途与显示不变 |
| 同一定义多次实例化 | 按实例 ID 追溯命中，不因共用模型串用状态 |

相同样本按非计时字段逐项核对。[0026 的 441 个样本](../../../Saved/Reports/Tests/WorldData/P7/Lab704/samples.csv)供复测。空起点表往返后保持空值，防止出现虚假出生点。

## 查询与显示

- 索引改动用 `test_contact_index.py`，显示分批用 `test_object_display.py`。都在 Scripts/Validation，依次传包目录及新报告目录。穷举对照空场、密集、均匀、负坐标、跨块、重叠与上下层，保留首个漏查、重复命中、顺序差异或错误支撑。
- 验证双时钟、30/60/144/不限帧、调试开关、双人与重试。各席位不能共享接触游标。缓存统计与逐步运动结果分别判定，查询成本另用[性能对照](../ridge-performance/SKILL.md)。

## 统一世界空间查询

OBJ-04 依赖 OBJ-01、OBJ-02 和 [DATA-04](../ridge-world-data/SKILL.md#分区随机读取与全量参考)。按[构建交付](../ridge-build-delivery/SKILL.md)持锁，准备 UE_59_ROOT、引擎 Python、匹配源码的完整 Development 包。$ref 是改动前的完整包，$pkg 是候选包。每次用新的字母数字 $id，保留失败日志。仅数据实验通过公开入口生成，不在原包改页。

~~~powershell
$out = "$PWD/Saved/Reports/Tests/WorldData/G20/$id"
$query = "Scripts/Validation/test_world_query.py"
& $py -I -B -X utf8 -u $query run $pkg "$out/${id}Run"
if ($LASTEXITCODE) { throw 'Spatial query failed' }
& $py -I -B -X utf8 -u Scripts/Validation/test_contact_index.py $ref "$out/Before/Index"
if ($LASTEXITCODE) { throw 'Index reference failed' }
& $py -I -B -X utf8 -u Scripts/Validation/test_contact_index.py $pkg "$out/Index" "$out/Before/Index"
if ($LASTEXITCODE) { throw 'Clock or contact changed' }
foreach ($side in 'Before','After') {
    $build = if ($side -eq 'Before') { $ref } else { $pkg }
    & $py -I -B -X utf8 -u Scripts/Validation/test_object_lab.py $build "$out/$side/Lab441" --object highShoulder
    if ($LASTEXITCODE) { throw "Collision matrix $side failed" }
}
& $py -I -B -X utf8 $query compare "$out/Before/Lab441" "$out/After/Lab441" "$out/Parity"
if ($LASTEXITCODE) { throw 'Collision samples changed' }
& $py -I -B -X utf8 -u $query shoulders $ref $pkg "$out/Wheels"
if ($LASTEXITCODE) { throw 'Cutbank wheel contact changed' }
~~~

- [合成几何](../../../Source/RidgeRide/Tests/World/WorldQueryTests.cpp)在 Solo/game.log 留下 SpatialQuery 和 SpatialHit。核对正反装配各 75 组索引与全量结果和 10 个缺区或旧世界拒绝，含 250 km/h 的一步及六步，斜障碍、擦边、连续命中、隧道和同桥四部件。另验同一部件的低顶必须挡住安全候选，相邻共面接缝应允许脚底相切。对照平面解析时间和旧支撑、球扫、阻力入口。首差按 reverse、row、实例和部件定位。
- [真实来源](../../../Source/RidgeRide/Tests/World/SpatialSourceTests.cpp)的 Solo、Split 查逐席 SpatialCamera 与无遮挡对照。Mountain 查两处实测路肩、旧树与迁移重叠。Missing 锁定整个页流，骑手在空区建席，离线探针仍查原桥面和空区。交叠查询须报告缺页且无部分结果，远端空区仍就绪。原桥面拒读对实车的影响另验 [PERF-05](../ridge-performance/SKILL.md#单席分区流送)。解锁后 Reload 逐部件核对桥、路、长栏、旋转树干、远区往返和上下层。核对 results.csv 的六条通过记录及基包清单。
- 默认矩阵 437 项，补 highShoulder 才是 441 项。compare 严格比较 samples.csv 中除 step_us 外每个字段，保留 differences.csv。旧 0026 的树名拼写差异见 [G15 记录](../../../Saved/Reports/Tests/WorldData/G15/)。不要做大小写归一化。另跑本技能的制作源、换件、近景和 test_object_display.py，接续[玩法验证](../ridge-playtest/SKILL.md#int-与-phy)的 Full、Modes、Shoulders、Replay。
- shoulders 复用[路肩采集](../ridge-performance/SKILL.md#路肩重分配与回退复核)的四秒轮胎轨迹。核对两包四档各前 480 步的状态、查询、事件、接触及第 121 至 480 步零热分配。结果写入 Wheels/summary.csv。仅验证功能，实际画面性能和分配栈另验。

## 骑手与恢复

在 RideLab 核对轮轴、脚踏、握把、髋肩、法线和前后轮分别落地。记录侧视间隙和首个穿插，区分代理与正式模型。固定地表和来向，分别改变速度、角度或高度，检查低肩横切、高肩侧擦和正冲。失衡到登车逐段检查接近、扶正、脚位、抓取与恢复控制权。补测另一席车辆、未靠近和重试中断。

模型接口按 [ART-02](../ridge-model-capability-qa/SKILL.md#骨架动作与接触接口)核对。复测时逐席对齐释放、目标建立、回位和中断步，分别报告模拟触发、导出试配和可见网格误差。
