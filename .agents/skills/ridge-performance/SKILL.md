---
name: ridge-performance
description: 复测 RidgeRide 加载、帧时间、固定步、空间索引、百万物件压力和版本回退时使用。
---

# RidgeRide 性能对照

以同机、同输入、同初态和同画质验证。指定 $py 为引擎 Python，$pkg 为候选完整包，$ref 为另一个保留的完整对照包。记录两者 BuildInfo、机器、驱动、缓存、后台负载和渲染参数。使用新的批次名 $id 和报告路径 $out，每步检查退出码。避免在同机编译或清理时把时延当作正式成绩。

## 单席分区流送

PERF-05 验证分区场地的就绪、等待、回收与输入。按[构建交付](../ridge-build-delivery/SKILL.md)持锁，使用引擎 Python 和同源 Development 包。$ref 指向前版完整包，$pkg 指向候选。先按 [DATA-04](../ridge-world-data/SKILL.md#分区随机读取与全量参考)冻结原样本、生成成本表并跑分区验证。关闭其他 UE 测试，保留新批次的实验包直到故障测试完成。

~~~powershell
$id = 'Stream' + (Get-Date -Format yyyyMMddHHmmss)
$out = "$PWD/Saved/Reports/Tests/WorldData/G21/$id"
$v = 'Scripts/Validation'
$run = "$out/${id}Run"
$trial = "$PWD/Saved/Packages/Win64/Experiments/${id}Run-Stream"
& $py -I -B -X utf8 -u "$v/test_world_streaming.py" $pkg $run
if ($LASTEXITCODE) { throw 'Streaming failed' }
& $py -I -B -X utf8 -u "$v/report_world_streaming.py" audit $run "$out/Audit"
if ($LASTEXITCODE) { throw 'Residency failed' }
& $py -I -B -X utf8 -u "$v/report_world_streaming.py" faults $trial $run "$out/Faults"
if ($LASTEXITCODE) { throw 'Interruption or detail failed' }
& $py -I -B -X utf8 -u "$v/report_world_streaming.py" resume $trial "$out/Faults" "$out/Resume"
if ($LASTEXITCODE) { throw 'Streamed resume failed' }
& $py -I -B -X utf8 -u "$v/report_world_streaming.py" collection $trial $run "$out/Collection"
if ($LASTEXITCODE) { throw 'GC stress failed' }
~~~

- [主测试](../../../Scripts/Validation/test_world_streaming.py)从冻结夹具发布 Stream、Small 和 Pressure。Live 的 Assembly 对比所有部件、重复命中和 2,048 件单向探索后的名称与映射。Cycle 延迟后台完成、撤销 AI 前瞻、急转请求、在交互后注入缺区，再做五次往返。按 world、ticket、safe 核对发布前可见数和等待期间步号。Commit 要求 15 次拒绝恢复前后快照相同，五次等待中 17 条输入按序只消费一次，1,000 步与连续运行一致。Display 核对共享模型、代理替换和退出清空。
- 核对四档 Ride 的 queue.csv、日志和 Live/Saved/whole.csv。逐步对照 480 步，121 至 480 步分配与重分配均为零。核对第 480 步前已经换区，所有发布均有相应轮廓，正常轨迹建席后等待帧为零。Small 删除远方 2,048 件后局部数量不变。Denied 锁住原出生区，Corrupt 在副本翻转桥面页一位，Budget 叠放长路。三者须记录原因、最后安全步零、请求状态 3，禁止发布或建席。Windows 启动器可能返回零，另查引擎日志。
- [重算](../../../Scripts/Validation/report_world_streaming.py)的 audit 只读原批次，换新输出目录即可。按原始顶点筛选同范围实例，硬依赖去重。calibration.csv 对照 G19 成本、原生驻留、含代理展开的限额和显存估计。Layer 的 0 为公用开销，1 至 8 对应消息层。Resource 的 0 至 3 为世界、人车板、UI、其他渲染对象，未知和进程余量另列。核对 Ready 的在途重叠、Display 的单帧限额和 Release 的耗时。缓存冷热指解码页持有情况。
- faults 只锁显示定义 Land，核对延迟原因和全量轨迹。另用 PERF-03 的 20 秒作业超时，核对 interrupted.json、最近完整快照、安全步、消费与分区票号。中断轮仅供诊断。若报 expired world，检查同世界发布时是否在步外为快照探针重新建立槽位表。严禁放宽异世界和错内容拒绝。resume 用同一实验包与已落盘快照启动新进程，将前缀和恢复段与完整 3,000 步参照逐步对照，核对事件、接触、所有输入和每 60 步位置。恢复时核对 SnapshotPrime 的补取范围与 SnapshotResume 的目标步。任意远区恢复仍需对应位置、稳定引用、内容匹配与预算验证。
- collection 在独立进程执行 UE 的 gc.CollectGarbageEveryFrame 1，每轮检查世界组件数回到初值。保留默认回收下未清扫的对象数，两次结果分别记录。复现首差时从对应 command.txt、原始输入与 BuildInfo 重建同条件，另跑 [OBJ-01、02、04](../ridge-contact-qa/SKILL.md)、[INT-02、Full 与跨场地](../ridge-playtest/SKILL.md)。实机画质、帧率与多席流送分开判定。

## 多席与高速流送

PERF-05 多席沿用上节的版本、目录和逻辑时钟。先冻结同源全量轨迹，按上节完成单席与故障测试。下列命令用全新批次，逐条检查退出码。独立复测最差样本，实机、换图和耗时采样关闭其他 UE 进程。实机探针用于检查墙钟与恢复，不签收帧率。

~~~powershell
$id = 'Multi' + (Get-Date -Format yyyyMMddHHmmss)
$v = 'Scripts/Validation'
$out = "$PWD/Saved/Reports/Tests/WorldData/G22/$id"
$experiments = "$PWD/Saved/Packages/Win64/Experiments"
$trial = "$experiments/${id}Init-Stream"
$split = "$experiments/${id}Opp-Stream"
function Invoke-StreamProbe([string]$Name,[Parameter(ValueFromRemainingArguments)][string[]]$Options) {
    & $py -I -B -X utf8 -u "$v/$Name.py" @Options
    if ($LASTEXITCODE) { throw "$Name failed" }
}
Invoke-StreamProbe test_stream_multiseat prepare $pkg "$out/${id}Init"
Invoke-StreamProbe test_stream_multiseat demands $trial "$out/Demand"
Invoke-StreamProbe test_stream_multiseat split $pkg "$out/${id}Opp"
Invoke-StreamProbe test_stream_matrix "$out/Matrix" '--package' $split '--independent'
Invoke-StreamProbe test_stream_matrix "$out/MatrixAudit" '--from-raw' "$out/Matrix" '--independent'
Invoke-StreamProbe test_stream_views $pkg "$out/${id}Sight"
Invoke-StreamProbe test_stream_wait run $pkg $trial "$out/Wait"
Invoke-StreamProbe test_stream_wait audit "$out/Wait" "$out/WaitAudit"
Invoke-StreamProbe test_world_travel "$out/Travel" '--package' $trial
Invoke-StreamProbe test_world_travel "$out/TravelAudit" '--from-raw' "$out/Travel"
Invoke-StreamProbe test_stream_multiseat travel "$out/Travel" "$out/Tickets"
Invoke-StreamProbe test_stream_multiseat live $trial "$out/Live"
~~~

- [动态需求](../../../Scripts/Validation/test_stream_multiseat.py)先用原始目录。撤销 AI 并回看无人区，实际锁住远处地表页，见 defer 才解锁。未就绪时无命中、本地不等。跟踪投掷、离车、边界扫掠和两类引用到期。INT-04 沿用[连续换图](../ridge-playtest/SKILL.md#世界生命周期与连续换图)的独立冷启动、两轮预热、二十轮热态和百万件对照，检查 cancel.csv 中 88 个有在途读的世界均取消并关闭，取消票不能发布。curve.csv 按轮列出每次退出菜单和该轮各阶段峰值，实际总时长从 run.json 取。
- [高速矩阵](../../../Scripts/Validation/test_stream_matrix.py)每次先从相同数据全量装配。Opp 仅将远端两棵灌木移至 −320 和 580 米，使两席各有独占冷页。Forward 实盘正序，Reverse 反序并在第 361 步注入缺页和 12 帧完成延迟。四档各跑五种布局，每条 1,200 步，检查 summary.csv、原始 matrix-waits.csv 和 matrix-resources.csv。建席、撤销重试、倒带和普通骑行停顿分列。冷读按首批已解码页复用为零判定，不清系统磁盘缓存。分开采集可用 '--order' Forward 和 Reverse 写入 Matrix 下同名子目录，再统一复算。定点复跑加 '--fps' 和 '--order'，不能代替完整审计。
- [历史重算](../../../Scripts/Validation/stream_history.py)逐席查输入、接触、起落、失衡和倒带历史。history.csv 核对初读、重装配、桥墩并列、队列与快照，slot-reuse.csv 须至少一次同槽换物件。仅本地槽位允许随装配改变。按 first.csv 定位首差，保留原 PB、日志和运行命令。
- [等待](../../../Scripts/Validation/test_stream_wait.py)对照全量与分区，第二席和交互后拒绝都要归还整步。逐次检查等待前后 PB、事件、输入边沿、恢复步和余债。精确时钟 4、500、1,500 毫秒与 live.csv 实际等待分列。[分屏](../../../Scripts/Validation/test_stream_views.py)在每个帧档分别延迟左、右视口，核对六个目标已渲染、投影至少 12×3 像素、距离不小于该步视距且至少提前 90 步。检查 Held、Road、Flight、Barrier 原图，另列真人辨识。
- live 在原生 4K 最高游戏画质与最高阴影压力各跑单人、分屏，检查 wall.csv。分屏另在第 20 秒中断，以最后完整快照启动新进程，核对 3,000 步内容、每 60 步位置、输入序号及第一段 60 步耗时。恢复墙钟从建席解码完成算起，禁止用停顿补步。另跑 OBJ-01、02、04、DATA-04、INT-02、03、统一 Full、跨场地、真实路肩和 441 项矩阵。

## 三种入口与重算

从工程根执行。只选一种入口时先运行初始化段。使用新的绝对报告目录。每条命令结束检查 `$LASTEXITCODE` 和 result.json。按行复现时从本批次的 command.txt 取参数，使用相同输入重新生成独立夹具和 UserDir。临时安装路径已失效，不能直接照抄。原始证据只读，重算用新目录。

```powershell
$env:UE_59_ROOT=(Get-ItemProperty 'HKCU:/Software/Epic Games/Unreal Engine/Builds').'5.9'
$py="$env:UE_59_ROOT/Engine/Binaries/ThirdParty/Python3/3.13/Win64/python.exe"
$env:PYTHON_EXE=$py
$pkg=(Resolve-Path .user/0027_*).Path
$ref=(Resolve-Path .user/0025_*).Path
$rollback=(Resolve-Path .user/0026_*).Path
$dev="$PWD/Saved/Packages/Win64/Unified/StepG1002"
$id=Get-Date -Format yyyyMMdd-HHmmss
$out="$PWD/Saved/Reports/Tests/Performance/G13/$id"
$build="$PWD/Saved/Temp/Tests/Probe$id"
$v='Scripts/Validation'
$suite="$v/perf_suite.py"
New-Item -ItemType Directory $out -ErrorAction Stop
& $py -I -B -X utf8 "$v/perf_checks.py" "$out/checks.json"
if ($LASTEXITCODE) { throw 'Check control samples' }
```

1. 开发快查 `& $py -I -B -X utf8 -u $suite quick "$out/Quick" --package $pkg`。只定位 real 单人与 L1 uniform 单人。功能专项从[验收索引](../../../Docs/Testing/验收索引.md#专项复跑与缺口)独立运行。
2. 正式对照 `& $py -I -B -X utf8 -u $suite compare "$out/Compare" --package $pkg --reference $ref`。固定负载与四种表示共用 1600 × 900 离屏，执行前先复算历史及门限反例。按 Report/decisions.csv 定位，comparisons.json 保留每对原值、配对差和分布。历史筛查另跑 `& $py -I -B -X utf8 $suite archive "$out/Archive" --dev $dev --package $pkg --reference $ref --rollback $rollback`。G13 专用归档校验开发包与 0027 的实物，列出 0025 和 0026 用途，复制失败样本、协议输入、比较器及路肩轨迹。历史失败应返回非零。轮换后保留 History，不依赖 current。
3. 完整压力先按下节持锁做采样副本，再运行 `& $py -I -B -X utf8 -u $suite stress "$out/Stress" --package $pkg --reference $ref --rollback $rollback --probe "$build/Probe"`。可加 `--modules legacy` 单测空流与 RenderRide，`--modules scale` 单测原五档 0026、0027、0027 复跑，`--modules live` 单测原负载正常呈现，`--modules moving` 单测循环骑行。子集只证明所测模块。五档原始 105 组每组一次，只判绝对预算、逐步一致和显示正确性。保留原严格比较失败及全部计数差，不作五次中位数推断。

重算例 `& $py -I -B -X utf8 $suite rejudge "$out/Recheck" --from-raw "$out/Compare"`。其他入口替换末尾目录，核对新旧 result.json 和分项表。setup.json、Tools、sources.csv、machine.txt、power.txt、各包清单与 run.json、trace.jsonl 共同确定本次条件和启动时间线。脚本变动先核对归档工具，条件改变先重测共同参考包。G13 用相同制作源比对 A/B/C/D、正式 PB 和 0014 轨迹，旧精度字段、比较器、时间窗口与失败见 History/Archive.md。更换协议先由同源分别生成两版制品，验证等价后再比对应项。

退出码按位合并，0 仅表示本次所选范围通过。1 功能或严格一致性失败，2 超预算或超容差，4 样本或配对不全，8 条件或波动待验，16 工具错误，32 实机未达标。已知失败允许继续收集独立模块，交接必须保留失败位。异常退出看 failure.txt、各轮错误、game.log。CPU 缺测只随轮注明。

## 同版与跨版

G13 的 A/B 使用 0025。以后核对紧邻 StepG1002 的改动时，单独开批，将 compare 命令的 `--reference` 指向 0027，`--package` 指向改动后的候选。入口核对完整 BuildInfo 和文件，0025 用 P6 查询对照，0027 用 P7 查询对照。新基准需先建立同源证据。不同参考包的差值分列。followup.csv 按负载、表示和指标关联 G11 遗留与本批超限，历史行保留原始参考包含义。

[判定实现](../../../Scripts/Validation/perf_judge.py)与[调度](../../../Scripts/Validation/perf_matrix.py)在开跑前冻结。AA、AAReview、AB、ABReview 各 300 次。每批按空场、实验场单人和双人、均匀与密集万件顺序。N 为候选，O 在 A/A 也用候选，A/B 改用 0025。每组第 0 轮普通启动兼预热，顺序 NA OA NB OB NC OC ND OD NR OR。随后五轮各自逆转上一轮，复核从相反方向开始。A、B、C、D、R 依次代表展开 JSON、展开 PB、共享 JSON、分块 PB、正式路径。每组固定一次复核，禁止按结果追加或筛选。各批单判，启动 0 不混入热态。原生画面在第 0 和第 6 轮各预热一次，按单批极差和两批中位差核对 FPS 的 5% 与 P95 的 5% 或 0.30 ms 中较大值。缺测保留实际记录，整组不能签收。旧窗口和绝对容差见下表。

同版噪声取两批中最大的单侧极差、同轮配对差绝对值、两侧中位数绝对差。组间按两种表示的同版噪声保守相加，另查第二种表示自身容差。两批都不超过原容差才算稳定。跨版沿用原五次中位数与未舍入容差，任一批超限保留超限位。任一侧极差过大、同版不稳、距阈值不超过噪声或两批结论不同均待验。两批稳定且均超限才标可复现回退。可分辨幅度至少为同版噪声与两批配对差极差的最大值。噪声内不报提速。分位取升序第 ceil(p × n) 项，中位数沿用原算法，离散程度含总体标准差。后台负载不改变判定。

## 实机采样

按模块查 Report/live 或 Report/moving 的 routes.csv。每行对应一次长测，含普通、冷缓存、热态和延迟控制各自的测量窗口、最慢帧位置与后台 CPU。各轮同名 JSON 另列画质、输入端点与缓存记录。核对 result.json 中的 errors 和 measured，缺失整轮时禁止只看表中已有行。

持锁运行 `& $py -I -B -X utf8 "$v/perf_probe.py" $pkg $build`。核对本机 Binaries、源文件、UBT 响应文件和 UE 5.9 61469031。只重新编译临时 RideTrace.cpp 并重链接，使用独立完整副本。仅内层游戏程序改变，核对 probe.json，两版用相同短回放交替测观察开销。原包只提供旧绘制和 720 步上限数据，不能倒推呈现。UE 19.44 与本机 MSVC 19.52 的空基类布局有差异，切换工具链先验证延迟标记注册和 D3D12 回调。

- 逐帧按 frame 对齐 present、draw、view 和已提交步。检查窗口、每席矩形、内部比例、动态分辨率、TAA、画质和阴影实值。全屏 3840 × 2160，左右各 1920 × 2160，静态内外比例均 1，关超分、帧生成、垂直同步及限帧。最高游戏档 sg 为 3，Cinematic 单独提升阴影为 4，阴影与 CSM 上限分别验证 2048 和 4096。记录 PSO 未命中、剩余预编译、着色器任务和日志，-1 表示没有编译管理器。
- 正常 CollisionLab real 沿用历史输入，按首次呈现预热 10 秒，首个跨越 90 秒终点的完整间隔也计入，至少 10,000 个间隔。两批各普通启动一次和五次独立热启动。冷缓存单列全新 UserDir 和显式启用的空 D3D12 驱动优化流水线库，校验实际文件，系统文件与驱动全局缓存未清。不能当作整机冷启动。原离屏、空渲染、正常实机、Cinematic 分开报告。原样本到达障碍或场地边缘可能长时间停住，保留静止时长。循环骑行独立按相同四种组合、窗口和轮次执行，首段沿用原输入，之后每 720 步重试，下一步释放重试，再下一步踩踏，第 260、300 步按下与松开跳跃，第 400 步停止踩踏。任何一席连续一秒位置无变化，该路线待验。里程含重置位移。
- 逐路线、逐模式按[阶段目标](../../../Docs/Roadmap/P00_底层架构与性能/阶段里程碑.md#画面性能目标)核对 120 FPS、P95 和逐轮长尾。6 个连续超预算间隔已跨过 50 ms，另判失败。模拟相对墙钟漂移超过 50 ms 或持续刷新超 50 ms 不推进均失败。单帧超过 50 ms 含无法归因的抢占保留并标出位置，禁止据后台占用归因。Cinematic 不设 120 保底，仍检查卡顿、样本与稳定性。
- 旧 CSV 每席四事件按原步精度核验。控制样本另加每席 40 次踏板变化，热态至少 30 次，消费 P95 不超过两步，反馈 P95 不超过六步。时间端点为回放步中点、提交后采样和首个含该步插值结果的 D3D12 Present 调用，不含设备、扫描输出和屏幕观测。步内输入另跑下节专项。
- 独立异常轮用强制日志刷新和 20 秒受控超时，仅终止本次作业树，每 60 步保存安全位置，每次消费落盘。interrupted.json 提供两席共同安全步、输入、位置、构建和已有队列日志。历史轮按原输入从头回放。支持完整快照的构建另按[中断恢复](../ridge-playtest/SKILL.md#全局快照与中断恢复)验证最近已发布快照与剩余全程。分区场地在 partitions 中保留不晚于安全步的最近 32 条请求与发布记录，按世界代次和票号回查。重诊断不计入正式时延。

## 输入记录开销与延迟

先按[步内输入与旧样本](../ridge-playtest/SKILL.md#步内输入与旧样本)验证正式包，复用其中的 $py、$pkg、$id、$out 和 $v。持锁制作本次唯一的独立探针。不得与构建和其他游戏测量重叠。每条命令检查退出码并保留 result.json，超限与待验仍需收集其余独立模块。

~~~powershell
$build="$PWD/Saved/Temp/Tests/Latency$id"
& $py -I -B -X utf8 "$v/perf_probe.py" $pkg $build
if ($LASTEXITCODE) { throw 'Probe compilation failed' }
& $py -I -B -X utf8 -u "$v/perf_input.py" "$out/Cost" --package $pkg
& $py -I -B -X utf8 "$v/perf_input.py" "$out/CostRecheck" --from-raw "$out/Cost"
& $py -I -B -X utf8 -u "$v/perf_input_latency.py" "$out/Latency" --package $pkg --probe "$build/Probe"
& $py -I -B -X utf8 "$v/perf_input_latency.py" "$out/LatencyRecheck" --from-raw "$out/Latency"
~~~

- [开关对照](../../../Scripts/Validation/perf_input.py)沿用 G13 正式路径 R，单人与分屏两种负载。四批各 24 次，AA 和 AAReview 两侧都录制，AB 和 ABReview 比较 OR 关与 NR 开。每侧预热一次、五次独立热启动，逆序复核。Report/decisions.csv 保留全部 28 项判定。检查 121–480 步的 Malloc 和 Realloc 均为零。计时含交互后的输入收集，HUD、审计格式化和帧末写盘不计入固定步，另查整帧间隔。CPU、质量、状态、缓存、事件和每席 40 次热输入必须留存。
- [延迟控制](../../../Scripts/Validation/perf_input_latency.py)使用同源采样副本，在前述 52 事件后，每席另有 40 次踏板变化，从 12.501 秒起间隔 2 秒。按同一计数器对齐预定采集时刻、提交后采样和首个反映该步的 D3D12 Present 调用。检查输入 PB、consumed.csv 与探针 input.csv 一一对应。若窗口调整导致同帧多次绘制，按席位检查首个包含消费步的绘制时间。预热 10 秒，测 90 秒，沿用 10000 帧间隔、每席 30 次及以上和原 P95 预算。原生 4K 最高游戏画质和 Cinematic 阴影各测单人和分屏一轮，在 Report/latency.csv 分列。核对逐轮 JSON 中的画质、长尾和漂移。该控制只测预定输入，不含真人设备和屏幕扫描，也不代签完整实机路线。

## 路肩重分配与回退复核

PERF-04 复用开头的引擎 Python 与目录变量。先取得 code.lock，按[构建交付](../ridge-build-delivery/SKILL.md)完整组包。只用与当前源码、Binaries 和 UBT 响应文件一致的包做探针。G14 两次构建在本机用[临时工作集配置](../../../Saved/Reports/Tests/Performance/G14/Writable.xml)按可写文件单独编译 RidgeRide，避免合并 Protobuf 初始化段。使用前备份 Saved/UnrealBuildTool/BuildConfiguration.xml，保留已有设置，检查 UBT 确实重建了目标 Makefile 且列出逐文件编译。构建后恢复原配置。不要混用旧对象或修改编译警告级别。

~~~powershell
$pkg = Get-Content Saved/Packages/Win64/Unified/current.txt -First 1
$g14 = "$PWD/Saved/Reports/Tests/Performance/G14"
$out = "$g14/$id"
$scratch = "$PWD/Saved/Temp/Tests/Shoulder$id"
$test = "$v/perf_shoulder.py"
& $py -I -B -X utf8 "$v/perf_alloc_probe.py" $pkg $scratch
if ($LASTEXITCODE) { throw 'Check probe compiler and linker logs' }
& $py -I -B -X utf8 $test run "$out/After" --package $pkg
if ($LASTEXITCODE) { throw 'Check original game' }
& $py -I -B -X utf8 $test run "$out/AfterProbe" --package $pkg --probe "$scratch/Probe"
if ($LASTEXITCODE) { throw 'Check stack capture' }
& $py -I -B -X utf8 $test run "$out/AfterWheels" --package $pkg --wheels
if ($LASTEXITCODE) { throw 'Check wheel trace' }
& $py -I -B -X utf8 $test check "$out/Review" --before "$g14/Before" --before-probe "$g14/StackBefore" --before-wheels "$g14/BeforeWheels" --after "$out/After" --after-probe "$out/AfterProbe" --after-wheels "$out/AfterWheels"
if ($LASTEXITCODE) { throw 'Check first divergence and hot allocations' }
~~~

原版三组是必须检出重分配的负例。新采集原版时先在对应旧工作区持锁生成匹配探针，分别执行上面三个 run，再传给三个 before 选项。G14 原始结果可直接用 check 离线重算，三个 after 目录换为 G14 下的 After、StackAllocG1406、AfterWheels，另加 `--intermediate "$g14/StackAllocG1405"` 验证只修复显示查询的中间版。check 输出到新目录。

核对 30、60、144、不限帧各前 480 步的状态、支撑查询、命中与事件。5 秒主样本保留 G10 条件，补充 4 秒样本在 600 行环形缓冲回卷前取齐 480 步轮胎间隙与接触。按第 121 至 480 步判定，正式整步、探针整步、附近障碍数组和每次镜头查询的 Malloc、Realloc 均须为零。summary.csv 分列首次分配步、容量及进程峰值。探针 Saved/stacks.txt 的 row 关联 Saved/buffers.csv 的帧、步与调用域。栈采样仅用于定位。controls.json 含首尾边界与逐值差异反例。

原五档以上一版为 Base、本次为 Candidate 执行下文五档命令。按 summary.csv 检查每行 over，并检查 display.csv 的 84 组显示。另用固定负载入口保存共同样本。复核历史超限运行 `& $py -I -B -X utf8 "$v/perf_attribution.py" "$out/History"`。默认重算 G11 与 G13 六批，保留 G13 退出码 11。追加 `--raw "$out/Compare"` 可核对新四批与 G11，另设输出目录。按 handoff.csv 的 evidence_id 对应 pairs.csv，再按轮次查 launches.csv。稳定回退必须单独归因、修复并成对复验，其余逐项保留原失败位和复核条件。不同参考包分列。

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
