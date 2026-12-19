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

## 骑手与恢复

在 RideLab 核对轮轴、脚踏、握把、髋肩、法线和前后轮分别落地。记录侧视间隙和首个穿插，区分代理与正式模型。固定地表和来向，分别改变速度、角度或高度，检查低肩横切、高肩侧擦和正冲。失衡到登车逐段检查接近、扶正、脚位、抓取与恢复控制权。补测另一席车辆、未靠近和重试中断。
