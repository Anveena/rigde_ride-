---
name: ridge-performance
description: 复测 RidgeRide 加载、帧时间、固定步、空间索引、百万物件压力和版本回退时使用。
---

# RidgeRide 性能对照

以同机、同输入、同初态和同画质验证。指定 $py 为引擎 Python，$pkg 为候选完整包，$ref 为另一个保留的完整对照包。记录两者 BuildInfo、机器、驱动、缓存、后台负载和渲染参数。使用新的批次名 $id 和报告路径 $out，每步检查退出码。避免在同机编译或清理时把时延当作正式成绩。

## 环境监测与干扰复现

PERF-02 用 [入口](../../../Scripts/Validation/perf_environment.py) 调固定负载 real 单人和五档 L1 uniform Solo single。沿用各自的 1600 × 900 离屏命令与正确性校验。此处检验采样与隔离，不评定 4K、帧率、五档预算或跨版回退。旧脚本直接运行只供功能和诊断使用。正式批次由入口持有全机互斥锁，使用全新报告目录。

```powershell
$pkg = (Resolve-Path '.user/0027_*').Path
$root = "$PWD/Saved/Reports/Tests/Performance/G12/$(Get-Date -Format yyyyMMdd-HHmmss)"
$envTest = 'Scripts/Validation/perf_environment.py'
$self = 'Scripts/Validation/perf_selftest.py'
& $py -I -B -u $envTest "$root/Pair" --package $pkg
$LASTEXITCODE
& $py -I -B $envTest "$root/Pair" --rejudge attempt-0/0-fixed
$LASTEXITCODE
```

- 输出码 0 表示当前检查通过，1 为功能或自检失败，2 为互斥或预检超时，3 为单轮干扰，4 为环境待验，5 为诊断。加 `--cases fixed` 或 `--cases scale` 仅测一个入口。加 `--diagnostic` 可在未通过空闲检查时运行，仍遵守互斥。功能失败优先报告。离线重判只读原始轮次并检查冻结配置摘要，退出码针对单轮。批次只取 `result.json` 中完整且 eligible 的组。
- G13 调用 `exclusive` 包住整个批次，用 `freeze` 创建报告并固定[阈值](../../../Scripts/Validation/perf_limits.json)，向 `paired` 传入有序槽位和回调。回调在自己的目录里用 `one` 运行单轮，返回判定。干扰和待验均保留整组，冷却后重新检查，按相同次序全部重跑。功能失败独立终止。不得将重试与前一次的个别结果拼接。
- `trace.jsonl` 的 start、end 和时间线均用本机 QPC 秒。用 RidgeReady 的 UTC 日志与 ready_ms 还原 GStartTime，交叉核对引擎初始化总时间。帧编号从 1 起，步范围包含两侧绘制及对时余量。五档最后 4 步只用同一视口后续绘制作时间上界，保留原 476 步末帧。退出为启动器返回的观测时刻。原始帧间隔、模拟步、卡顿、传感器与错误始终保留。
- CPU 行为 PID@创建时间、归属、映像名、区间用量，100% 等于一个逻辑核，cores_pct 按逻辑核列出。GPU 行为 PID@创建时间、归属、适配器 LUID 和物理节点、引擎号、驱动引擎名、运行时间增量占区间的百分比。驱动可能延迟结算，原始比值可超过 100%。各引擎分列，CUDA 在本机可能记到 3D。显存两列为独占和共享字节。内存为可用与提交字节，磁盘为读写字节增量，换页为输入输出页数。可选传感器按 MHz、mW、摄氏度和 NVML 降频原因位掩码记录，不可读时缺省或为空。频率变化不单独归因于外部干扰。

### 环境自测

每次选择一个模块运行并核对退出码。受控负载要求本机 NVIDIA CUDA 驱动，限时运行，关闭管道可停止。独占时段先做 contracts、sensitivity，再做 contest、overhead，最后跑完整配对。diagnostic 只定位竞争来源，不签收独占校准。

```powershell
$test = 'contracts'
& $py -I -B -u $self $pkg "$root/$test" $test
$LASTEXITCODE
```

| 模块 | 检查与证据 |
| --- | --- |
| contracts | 真实二次启动阻塞与可控断采、拒绝访问、退出、PID 复用、崩溃、重试。核对 checks.json |
| sensitivity | CPU 与 GPU 各五档时长、三个起始相位。核对 sensitivity.json、负载身份与事件重叠，不能把单次命中当成稳定下限 |
| contest、diagnostic | 启动前、稳态突发和持续竞争分开。核对 contest.json、load.json、时间线、触发源、退出和回收。诊断成功返回 5 |
| overhead | 开关采集各一次预热和五次热启动，交替顺序。核对 overhead.csv 和 budget.json，关闭采集的轮次只用于开销估算。若受干扰保留整批并重新开批 |

## 选用例

- 固定负载执行 `& $py -I -B Scripts/Validation/test_world_baseline.py $pkg $ref $id`。空场、真实、均匀万件和密集万件做单人及指定分屏。校验 [固定样本](../../../Scripts/Validation/Fixtures/World/SHA256SUMS)的目录、几何、物理属性、七份地形哈希和 121–480 步轨迹。渲染交替实跑两个保留版本，报告中明确标注各自构建号，禁止冒充原 0014 的实时性能。
- 编码、去重与分块执行 `& $py -I -B Scripts/Validation/test_world_trial.py $pkg $id --compact`。分别记录正式读取、四种表示及组间变化，核对无流、单块和跨块。对照脚本 [test_world_migration.py](../../../Scripts/Validation/test_world_migration.py) 使用固定 P3 报告，只用于对应版本的比较。
- 五档按下列次序执行。只跑单档可定位问题，结论注明覆盖范围。脚本使用独立副本，切勿手改基包。

```powershell
& $py -I -B -u Scripts/Validation/test_world_scale.py $ref "$out/Base" --level 1 2 3 4 5
if ($LASTEXITCODE) { throw 'Reference failed' }
& $py -I -B -u Scripts/Validation/test_world_scale.py $pkg "$out/Candidate" --level 1 2 3 4 5
if ($LASTEXITCODE) { throw 'Candidate failed' }
& $py -I -B Scripts/Validation/report_world_scale.py "$out/Base"
if ($LASTEXITCODE) { throw 'Reference report failed' }
& $py -I -B Scripts/Validation/report_world_scale.py "$out/Candidate" "$out/Base"
if ($LASTEXITCODE) { throw 'Comparison failed' }
```

## 判定

压力为 1 千、1 万、10 万、50 万、100 万件。L1 至 L5 合计模拟步 P95 预算依次 100、200、200、2000、2000 μs。核对逐步正确性、预热后分配、单人与分屏显示和 16 席集中及分散模拟。16 席没有覆盖完整赛事。记录候选数量、峰值内存、首次可操控和渲染帧。预计算可骑三角形计入索引，消息总耗时已含索引。

按相同机器、构建配置、样本窗口和负载逐项比较。每组预热一次，至少五次独立热启动。逐次统计加载各项、首帧、可操控、峰值和稳态工作集、显示帧和模拟步 P95，比较各自的五次中位数。可接受回退取 5% 和下表绝对值中较大者，保留 P99、最大值、失败和普通启动数据。若极差超过容差且结论依赖噪声，交替跑同批对照复核，仍无法区分则标为待验。单次离群保留并定位，不以剔除样本或放宽限值过关。

| 范围 | 绝对容差 |
| --- | ---: |
| 消息总时间及读取、解析、引用、转换、索引各项 | 0.05 ms |
| 物件网格加载、显示创建各项 | 0.10 ms |
| 首帧、可操控 | 50 ms |
| 峰值、稳态工作集 | 16 MiB |
| 显示帧 P95、全部在场席位合计模拟步 P95 | 0.30 ms、2 μs |

每个席位的工作计入同一模拟步。微小阶段低于容差时不宣称提速。正式路径、表示对照与同版组间结果分列。消息总时间包含索引。不同缓存条件、预热窗口、录像时长与构建不能直接相除。

保留原始 CSV、波动标记、首个偏差和未测项。分列绝对预算、相对回退、正确性与真人体验。复核 0026 时从 [68 项对照表](../../../Saved/Reports/Tests/WorldData/P7/Run01/Followup01/outliers.csv) 逐项核对，包含原来未过的 5 项正式路径、11 项表示对照、2 项组间比较，不能只测优化目标。
