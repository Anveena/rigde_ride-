---
name: ridge-performance
description: 复测 RidgeRide 加载、帧时间、固定步、空间索引、百万物件压力和版本回退时使用。
---

# RidgeRide 性能对照

以同机、同输入、同初态和同画质验证。指定 $py 为引擎 Python，$pkg 为候选完整包，$ref 为另一个保留的完整对照包。记录两者 BuildInfo、机器、驱动、缓存、后台负载和渲染参数。使用新的批次名 $id 和报告路径 $out，每步检查退出码。避免在同机编译或清理时把时延当作正式成绩。

## 后台 CPU 记录

PERF-02 随每次启动记录后台 CPU。日常使用的应用可以照常运行。后台负载不决定是否开测，不触发补跑或剔除样本。功能错误、性能预算及同版波动仍按各自标准判定。

固定负载、表示对照与五档通过共用启动函数自动记录。[单独验证入口](../../../Scripts/Validation/perf_environment.py) 按顺序各跑一次 real 单人和 L1 uniform Solo single，沿用 1600 × 900 离屏命令和正确性校验。这个入口只验证记录功能。同机同时启动两套该入口时，后者等待批次锁，超时返回 2。无空闲检查。

```powershell
$pkg = (Resolve-Path '.user/0027_*').Path
$root = "$PWD/Saved/Reports/Tests/Performance/G12/$(Get-Date -Format yyyyMMdd-HHmmss)"
$envTest = 'Scripts/Validation/perf_environment.py'
& $py -I -B Scripts/Validation/perf_selftest.py "$root/Checks"
if ($LASTEXITCODE) { throw 'CPU accounting self-test failed' }
& $py -I -B -u $envTest "$root/Pair" --package $pkg
if ($LASTEXITCODE) { throw 'Check the batch result' }
& $py -I -B $envTest "$root/Pair" --rejudge 0-fixed
if ($LASTEXITCODE) { throw 'Check the recorded round and CPU summary' }
```

- 每轮先看 `cpu.json`。external 为除游戏进程树和采集器外可归属进程的合计，包含系统进程。applications 按映像名合并同时运行的多个实例，按全轮平均占用降序列出。mean_pct 是按区间时长加权的整机百分比，peak_pct 是同一区间的最高合计，不能直接相加各应用的峰值。24 个逻辑核上占满一个核约为 4.17%。
- [采样设置](../../../Scripts/Validation/perf_limits.json) 决定采样周期。`trace.jsonl` 用单调时钟秒记录区间，CPU 行依次为 PID@创建时间、归属、映像名、进程 CPU 时间增量（100 纳秒）。极短的退出尾段并入前一区间。两次采样之间退出的进程可能漏记。缺测原因见 `run.json` 的 errors，完全缺测的数值为 null，不影响游戏退出码。
- 自测覆盖同名进程、加权平均、峰值、PID 复用、无权限、受控后台 CPU 负载和非零退出。批次的 `result.json` 汇总每轮外部 CPU。用 `--cases fixed` 或 `--cases scale` 单测一个入口，`--rejudge` 只读重算对应目录。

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
