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

## 集成版遗留复测

PERF-06 在工程根持锁，按[构建交付](../ridge-build-delivery/SKILL.md)使用匹配源码、Binaries、UBT 和完整 Development 包。先完成 RACE-03 分区实验与独立原版回归。每次使用全新目录，串行采集，不与构建、其他 UE 测试或清理重叠。每条命令检查退出码、日志和对应结果。既有失败位保留，继续其他独立模块。历史资料在 [G13 原始归档](../../../Saved/Reports/Tests/Performance/G13/History01/History/Archive.md)，缺文件或夹具摘要不符时不得签收。

~~~powershell
$env:UE_59_ROOT=(Get-ItemProperty 'HKCU:/Software/Epic Games/Unreal Engine/Builds').'5.9'
$py="$env:UE_59_ROOT/Engine/Binaries/ThirdParty/Python3/3.13/Win64/python.exe"
$env:PYTHON_EXE=$py
$pkg=Get-Content Saved/Packages/Win64/Unified/current.txt -First 1
$ref=(Resolve-Path .user/0025_*).Path
$old=(Resolve-Path .user/0026_*).Path
$hist=(Resolve-Path .user/0027_*).Path
$id='G28'+(Get-Date -Format yyyyMMddHHmmss)
$out="$PWD/Saved/Reports/Tests/Performance/G28/$id"
$v='Scripts/Validation'
$s="$out/Scale"
$trial="$PWD/Saved/Packages/Win64/Experiments/$id-Stream"
$scratch="$PWD/Saved/Temp/Tests/$id-Stack"
$c="$PWD/Saved/Temp/Tests/$id-Cursor"
New-Item -ItemType Directory $out -ErrorAction Stop
& $py -I -B -X utf8 -u "$v/perf_attribution.py" "$out/History"
& $py -I -B -X utf8 -u "$v/perf_cursor.py" history "$out/HistoryCursor"
& $py -I -B -X utf8 -u "$v/test_stream_multiseat.py" split $pkg "$out/$id"
~~~

### 路肩和满员热分配

~~~powershell
$test="$v/perf_hotpaths.py"
& $py -I -B -X utf8 -u $test build $pkg $trial $scratch
& $py -I -B -X utf8 -u $test shoulder $pkg $scratch "$out/Shoulder" $hist
& $py -I -B -X utf8 -u $test shoulder-audit "$out/Shoulder" "$out/ShoulderAudit"
& $py -I -B -X utf8 -u $test grid $trial $scratch "$out/Grid"
& $py -I -B -X utf8 -u $test grid-audit "$out/Grid" "$out/GridAudit"
~~~

- [探针](../../../Scripts/Validation/perf_alloc_probe.py)只重链接独立副本。核对两份原始清单、内层程序和 probe.json。路肩用 G10 五秒样本和四秒轮胎记录。检查 maps.csv 原始差异和解码场景，Audit/Parity/summary.csv 分列原版、中间版、修复版和候选。strict.csv 和 changes.csv 逐值列出前 480 步非计时差异。0027 必须检出热分配，G14 修复版与新包状态、接触、事件和非计时字段应相同。
- [满员](../../../Scripts/Validation/perf_hotpaths.py)沿用 RACE-03 的 20 次满员启动。每局第 121 至 1,800 步保持原 RideBaseline 整步范围，含诊断与换区。热步 Malloc、Realloc、解析、网格加载都须为零。探针扩充记录容量，自动化退出前落盘。比对 G27 Run04 的输入、逐席轨迹、事件、状态与接触。按 summary.csv 和 Saved/attempts.csv、allocations.csv 的 row 查 grid-stacks.txt 的分阶段、冷热与分配类型首栈。按赛局和 safe+1 对齐流送发布，故障重试另查 committed。加 --only Forward-2-60 可定位，不代签全量。用 grid-audit 重算 G28/Grid02 负例须返回 1，第 141 步首差。采样不签收呈现速度。

### 支撑面存储

修改支撑面布局或查询范围时，先以匹配的上一版完整包为 $previous，按下列顺序回归，再用当前包的独立副本在装配完成后导出逐体面数和面原始字节。沿用上文的新批次和持锁环境。只读复算使用原始 Faces 目录，输出到未存在的目录。

~~~powershell
& $py -I -B -X utf8 -u "$v/test_contact_index.py" $previous "$out/Before/Index"
if ($LASTEXITCODE) { throw 'Previous contact index' }
& $py -I -B -X utf8 -u "$v/test_contact_index.py" $pkg "$out/Index" "$out/Before/Index"
if ($LASTEXITCODE) { throw 'Current contact index' }
& $py -I -B -X utf8 "$v/perf_faces.py" run $pkg "$PWD/Saved/Temp/Tests/$id-Faces" "$out/Faces"
if ($LASTEXITCODE) { throw 'Capture support faces' }
& $py -I -B -X utf8 "$v/perf_faces.py" audit "$out/Faces" "$out/FacesAudit"
if ($LASTEXITCODE) { throw 'Audit support faces' }
& $py -I -B -X utf8 Saved/Reports/Tests/Performance/G28/G2811/negative.py
if ($LASTEXITCODE) { throw 'Support face controls' }
~~~

密集、均匀、真实三组使用 G2810/G2810-Before2 留存的 CacheG2809 原始输出与固定摘要，缺失、摘要改变或构建清单不一致均停止该项验收。逐字段重算可能改变投影边界末位。查 faces.csv、首个不同的体、面、字段及字节，另核对状态、事件和查询。末条命令在临时副本中复验 G2811 留存的九个负例。独立探针只用于诊断，正式耗时仍取未插桩包。

### 缓存和五档

~~~powershell
& $py -I -B -X utf8 -u "$v/perf_cursor.py" build $pkg $c
& $py -I -B -X utf8 -u "$v/perf_cursor.py" run $pkg $c "$out/Cursor"
& $py -I -B -X utf8 -u "$v/perf_cursor.py" audit "$out/Cursor" "$out/CursorAudit"
& $py -I -B -X utf8 -u "$v/report_capacity_scale.py" Saved/Reports/Tests/WorldData/G11/Run01/Candidate "$s/Projection" --prepare $pkg
& $py -I -B -X utf8 -u "$v/test_world_scale.py" $old "$s/Base" --legacy
& $py -I -B -X utf8 -u "$v/test_world_scale.py" $hist "$s/Historical" --legacy
& $py -I -B -X utf8 -u "$v/test_world_scale.py" $pkg "$s/Legacy" --legacy
& $py -I -B -X utf8 -u "$v/test_world_scale.py" $pkg "$s/Candidate"
& $py -I -B -X utf8 -u "$v/test_world_scale.py" $pkg "$s/Repeat"
& $py -I -B -X utf8 "$v/report_world_scale.py" "$s/Base"
& $py -I -B -X utf8 "$v/report_world_scale.py" "$s/Historical" "$s/Base"
& $py -I -B -X utf8 "$v/report_world_scale.py" "$s/Legacy" "$s/Historical"
& $py -I -B -X utf8 "$v/report_world_scale.py" "$s/Candidate"
& $py -I -B -X utf8 "$v/report_world_scale.py" "$s/Repeat" "$s/Candidate"
& $py -I -B -X utf8 "$v/perf_cursor.py" history "$out/Reproduced" --raw $s
& $py -I -B -X utf8 "$v/perf_scale_bridge.py" $s "$out/ScaleAudit"
~~~

- [游标诊断](../../../Scripts/Validation/perf_cursor.py)的 history 保留退出 1，须核对 result.json 确为 30 组、200 步、1,180 命中差，496,800 条逐席状态与接触完全一致。audit 用六份旧格式集中夹具旁路重算两套失效策略，不改实际查询与校正。按 first.csv 查 cursor-stack.txt、cursor-calls.csv 与 attribution.csv，所有变化都要有对应的调用序号和旧键。故意破坏代次、坐标、席位或调用序号须拒绝。
- [五档复算](../../../Scripts/Validation/perf_scale_bridge.py)按上文原预算审计每批 105 组和 84 组画面，另保留原严格比较器首差。检查 result.json 的 inputs_ok、verified_prefix、history_reproduced 和缺失项。观察 observations.csv、deltas.csv、differences.csv、pairs.csv 与 archive.csv。实例槽位按单部件夹具和顺序映射，核对覆盖命中的三种布局前缀与稳定键。小规模查原生明文，大规模查原生 CRC 和全量身份字段投影。旧文件没有直接导出稳定键。复算用新目录，同版成功不能抵消跨版失败。
- 若自动化日志截断导致整批不足 105 组，先保存原始失败和整套复算。原命令换全新输出目录重跑该批全部 105 组并运行原严格比较器。独立复算可在上面的五档复算命令换新输出目录并追加 `--repeat Legacy "$s/Legacy02"`，按实际批名和路径填写，核对 sources.json。只允许整批复核缺测，不得替换完整批次、拼接样本或据耗时挑选轮次。

正式万件密集负载出现引用阶段稳定回退或需要核对显示创建改动时，用[相邻版本专项](../../../Scripts/Validation/perf_reference.py)独立核对改动。两包都须能读取当前身份格式，保留 0025 的原始对照和失败，勿用本组替换。原始定位见 [G28 报告](../../../Saved/Reports/Tests/Performance/G28/G28.md)。装配变动加跑 [DATA-03](../ridge-world-data/SKILL.md#身份名称池与容量)，无完整 AllocG1406 时用 G15/Old02 原始数据复算历史项，另存相邻两版完整现格式容量结果。

```powershell
$previous=(Resolve-Path 'Saved/Packages/Win64/Unified/DisplayG2816').Path
& $py -I -B -X utf8 -u "$v/perf_reference.py" "$out/Ref" --package $pkg --reference $previous
$measured=$LASTEXITCODE
& $py -I -B -X utf8 -u "$v/perf_reference.py" "$out/RefAudit" --from-raw "$out/Ref"
if ($LASTEXITCODE -ne $measured -or $measured) { throw "Check Ref and RefAudit, measured $measured" }
```

四批 AA、AAReview、AB、ABReview 各 12 次，顺序取 G13 正式 R 的 dense-1。每侧一次普通启动、五次热启动，按原 14 项门限判断。检查 plan.json、原始载荷与命令、版本、计数差、活动 CPU、各批 runs.csv 和 tails.csv。result.json 的 reference 仅表示引用阶段，其他项见 comparisons.json。查看同版波动、两个差值与超限位。装配测试同时校验全部单字节、非法名称、大小写、保留词、碰撞链、扩容和重置，任一失配均为功能失败。

改动显示创建时，运行 [OBJ-01](../ridge-contact-qa/SKILL.md#按问题选测试)，核对重复尺寸和朝向、近似值及缓存替换后的变换矩阵，以及每个实际实例的 ID、支点与朝向。从 comparisons.json 查 create_ms 和 mesh_ms，另按同次启动将二者相加观察总开销。两项仍独立按原门限判定。用五档原始数据核对模型数量、裁剪距离、逐步状态与分配，保留各档全部样本。

改动模板引用时，用[身份回归](../../../Scripts/Validation/test_world_identity.py)核对两种模板交替命中、第三种淘汰、跨表拒绝、命中时的实例唯一性与稳定 ID。用[消息读入](../../../Scripts/Validation/test_runtime_messages.py)核对第 257 项跨块引用，重算 CRC 后只改名称大小写仍须拒绝。相邻版两种格式各自核对压力轨迹和本地回放，单列耗时。

#### 分离加载和运行中的显示帧

万件负载的显示帧 P95 超限时，用[显示诊断](../../../Scripts/Validation/perf_display.py)检查同一路径下完整显示、仅物理和两种独立网格。仅在临时副本调整绑定，保持输入和物理流相同。脚本调用 [DisplayUnits](../../../Source/RidgeRide/Tests/World/DisplayFrameTests.cpp)，用原生限时退出以保存逐步记录。自动化强制退出可能跳过 EndPlay。诊断与正式计时串行且分列。

~~~powershell
& $py -I -B -X utf8 -u "$v/perf_display.py" $pkg "$out/DisplayUnits"
if ($LASTEXITCODE) { throw 'Check display captures' }
& $py -I -B -X utf8 -u "$v/perf_display.py" $pkg "$out/DisplayReplay" --controls "$out/DisplayUnits/Controls" --singles "$out/DisplayUnits/Singles"
if ($LASTEXITCODE) { throw 'Check display replay' }
~~~

比较两份 Audit 下的 units.csv 和 intervals.csv。先检查 480 步状态、事件、计数和热步零分配，再核对每个绘制间隔、引擎采样、同步加载和在途包。GPU 非零样本数须与窗口长度一致才引用 GPU 分位数。线程与 GPU 读数可能滞后，不能相加或据此认定单帧阻塞原因。四种显示条件只用于定位，不能替代原始交替组或原生 4K 验收。

#### 定位图形队列开销

需要拆分 GPU 阶段时用[图形队列诊断](../../../Scripts/Validation/perf_display_passes.py)。已有原始 CSV 时只执行离线复核。新采集使用 UE 5.9 自带 CSV 统计，关闭独立采集线程，串行执行四种条件，每种一次。原始记录保留在原位置。退出码异常、数据截断或 CPU 对齐失败均应先查原因。

~~~powershell
& $py -I -B -X utf8 -u "$v/perf_display_passes.py" $pkg "$out/DisplayPasses"
if ($LASTEXITCODE) { throw 'Check GPU capture and game exit' }
& $py -I -B -X utf8 -u "$v/perf_display_passes.py" $pkg "$out/PassReplay" --from-raw "$out/DisplayPasses/Controls" "$out/DisplayPasses/Singles"
if ($LASTEXITCODE) { throw 'Check GPU replay' }
~~~

对比两份 Audit 的六张表。passes.csv 按原绘制序号核对游戏与渲染线程时间，totals.csv 分列原始统计项，regions.csv 保留各 60 步段，shifts.csv 单列前后四行的敏感性。GPU 分项是图形队列独占忙碌和等待时间。不同管线读数可有延迟，不按最优偏移重排，不能相加分位数。空列表示没有该统计项。采集开销影响帧时间，只比较同一诊断条件，保留正式判定。

#### 核对阴影级联与静态缓存

[阴影诊断](../../../Scripts/Validation/perf_shadow.py)只在独立副本比较 UE 滚动缓存。保持原包、输入、质量和实例数。单视口依次采集两份独立命令构建的结构快照、两份正常批处理计时。结构采集只读 GPU 间接参数和实例索引，DumpGPU 会阻塞渲染，不引用这两份的时间。分屏只采集正常批处理。原始目录中不能有空格或逗号。

~~~powershell
& $py -I -B -X utf8 -u "$v/perf_shadow.py" $pkg "$out/Shadow"
if ($LASTEXITCODE) { throw 'Check shadow captures' }
& $py -I -B -X utf8 -u "$v/perf_shadow.py" $pkg "$out/ShadowSplit" --split
if ($LASTEXITCODE) { throw 'Check split shadow captures' }
~~~

已有记录只按 --from-raw 后的目录顺序离线复核。单视口为 ShadowLive、ShadowCache、BatchedLive、BatchedCache，分屏为后两者并加 --split。draws.csv 保留四级实际提交、主视口外投影和缓存复制。lod_changes.csv 只追踪同次进程中两个快照均提交的 GPU 实例号。跨级重合不能直接删除。dump_skew.csv 记录抓帧造成的线程差异。totals.csv 只使用无抓帧且逐条对齐的批处理记录。正式画质、左右分屏影像一致性与跨版判定仍须独立验收。

### L1 密集单人独立复核

五档主批和同版复测完成后，用 [perf_focus.py](../../../Scripts/Validation/perf_focus.py) 核对两个完整版本。每次确认 $previous 是前一版，$pkg 与本批 Scale/Repeat 的构建清单相同。沿用原始地图摘要、命令、1600 × 900 低画质、单人、四批顺序和统计窗口。

~~~powershell
$focus="$v/perf_focus.py"
& $py -I -B -X utf8 -u $focus "$out/Focus" --repeat "$s/Repeat" --reference $previous --package $pkg
$measured=$LASTEXITCODE
& $py -I -B -X utf8 -u $focus "$out/FocusAudit" --repeat "$s/Repeat" --from-raw "$out/Focus"
if ($LASTEXITCODE -ne $measured -or $measured) { throw "Check Focus and FocusAudit, measured $measured" }
~~~

核对 Focus/Report 和 FocusAudit 的 result.json、samples.csv、tails.csv、pairs.json 和存在时的 slow.csv。检查 48 次启动的版本、普通与热轮、CPU、状态、命中和分配。每次取第 121 至 480 步 P95 与 100 μs 比较，普通轮和热轮超限单列。另判同版噪声与相对回退。历史负例用 [CacheG2803 原始目录](../../../Saved/Reports/Tests/Performance/G28/G2803/Focus)和同批 Scale/Repeat 复算，应返回 10 并检出两次超限。第四轮 Focus 首批必须因缺少实测视距字段被拒绝，Focus02 保留独立补批结果。

只在缺测时按原顺序和参数新建空目录整批补跑。原批日志、超限和退出码保留，禁止拼接、择优或用启动配置代替实测字段。线程周期、切换和栈只用于独立诊断，禁止据此扣时间、剔除样本、替代主批或覆盖失败。

#### 线程切换和 DPC 入队诊断

在同一构建及 Scale/Repeat 上使用 [perf_dispatch.py](../../../Scripts/Validation/perf_dispatch.py)。限 Windows 单处理器组、最多 64 个逻辑处理器。运行前逐核核对 PerfOS 原始计数，校准失败停用。沿用本节的全新目录和串行规则。

~~~powershell
$dispatch="$v/perf_dispatch.py"
$tmp="$PWD/Saved/Temp/Tests/$id-Dispatch"
& $py -I -B -X utf8 -u $dispatch build $pkg $tmp
if ($LASTEXITCODE) { throw 'Dispatch build failed' }
& $py -I -B -X utf8 -u $dispatch run $pkg $tmp "$s/Repeat" "$out/Dispatch"
$measured=$LASTEXITCODE
& $py -I -B -X utf8 -u $dispatch audit "$out/Dispatch" "$s/Repeat" "$out/DispatchAudit"
if ($LASTEXITCODE -ne $measured -or $measured) { throw "Check Dispatch and DispatchAudit, measured $measured" }
~~~

原包和临时探针每对反转先后顺序，共 32 对。检查 calibration.json、plan.json、runs.csv、steps.csv 和 result.json。核对每次 480 步及探针 11,520 个热步，按切换或迁移、同核有入队、两者皆无分列。外层采样窗口较宽，DPC 入队不证明执行或耗时。不得替代正式测试、删除离群值或将探针调度归到另一次原包运行。复算[第五轮诊断](../../../Saved/Reports/Tests/Performance/G28/G2805/Dispatch5)需配同轮 Scale/Repeat，原包两次超限，退出 2。

第八轮起，探针在 dispatch-windows.csv 保存 480 步读数及计时全部结束后的 128 对空读。每个视口各检查 32 份，核对计划、采集前后拓扑、时钟、线程及原始计数。用 [perf_dispatch_windows.py](../../../Scripts/Validation/perf_dispatch_windows.py) 复算 windows.csv、empty.csv 和 cohorts.csv。steps.csv 中 probe_bucket 记录原探针分类，bucket 同时核对规模计时的两个端点。切换计数增加或四个端点任一不一致都归 switch_or_move。旧格式按采集时的源码摘要识别，禁止向历史样本补造计数。

对照[第八轮](../../../Saved/Reports/Tests/Performance/G28/G2808/G2808.md)时，用同一 CacheG2807 的 G2807/Scale/Repeat 和 G2808/low1/Dispatch 或 G2808/low2/Dispatch。给 audit 传对应的 --view low1 或 --view low2，输出到新目录，对照 Review。单视口应保留 22-control 超限并退出 2。双视口应退出 0，18-probe 第 399 步由 neither 改为 switch_or_move。用 perf_selftest.py 加新报告目录检查错序、篡改和缺测拒绝。分组内每个慢步与其余 31 次探针同一步的中位数比较，线程周期和耗时分别列比值。空读不作扣时依据，周期不换算成抢占时长。

#### 核对采样干扰

在有 dispatch-windows.csv 的批次上运行 [impact](../../../Scripts/Validation/perf_dispatch_impact.py)。沿用采集时的 Scale/Repeat、视口和全新输出目录。先执行完整 audit 并保留其退出码，原始超限仍要报告。上节的第五轮旧记录只能用 audit。单视口示例如下，双视口使用对应目录和 --view low2。

~~~powershell
& $py -I -B -X utf8 "$v/perf_dispatch.py" impact "$out/Dispatch" "$s/Repeat" "$out/Impact" --view low1
$impactCode=$LASTEXITCODE
if ($impactCode -ne $measured -or !(Test-Path "$out/Impact/exposure.csv")) { throw 'Verify Impact' }
~~~

核对 Audit 与同批审计输出一致，paired.csv 应有 32 对共 11,520 个热步，exposure.csv 保留先后次序、原包和探针各自的整步 P95、慢步数、起止处理器变化及 128 对空读的耗时分布。每次显示更新记录四步，slot 是步在这四步中的位置。规模计时器的两次读数位于计数器采样内，规模记录的起止核心在采样外。四个核心端点不同只能表明整个窗口内发生过变化。禁止扣减空读、套用另一进程的线程数据或以探针通过冲销原包失败。

[第十二轮](../../../Saved/Reports/Tests/Performance/G28/G2812/G2812.md)的逐核中断实验显著干扰采样，已淘汰。仅用 impact 离线复核 G2812/low1/Dispatch 和 G2812/low2/Dispatch，配 G2811/Scale/Repeat。核对采集源码摘要、逐核校准、原始计数及 interrupts.csv。现行采集保持原轻量探针，不向历史记录补造中断数据。

#### 复核显示更新内的步序

用 [perf_phase.py](../../../Scripts/Validation/perf_phase.py) 离线核验[第十三轮](../../../Saved/Reports/Tests/Performance/G28/G2813/G2813.md)的固定版本和夹具。每个视口使用独立新目录。该诊断对照保留原 480 步、起止计时与输入。原包 C 和探针 0 使用标准四步显示，探针 1、2、3 只在完成 120 步后第一次更新少执行对应步数，后续仍每次四步，最后一次补齐。正式五档及 Focus 的显示检查不接受错位序列。

~~~powershell
$base="$PWD/Saved/Reports/Tests/Performance/G28"
foreach ($view in 'low1','low2') {
    & $py -I -B -X utf8 "$v/perf_phase.py" "$base/G2813/$view" "$base/G2811/Scale/Repeat" "$out/Phase-$view" --view $view
    if ($LASTEXITCODE) { throw "Check phase $view" }
}
~~~

每个视口核对 50 次启动、24,000 步、5,120 对空读以及全部状态、命中、查询和显示记录。runs.csv 保留每次第 121 至 480 步的整步 P95 和原判定。steps.csv 保留所有步，原包没有线程周期。matched.csv 按相同轮次、相同步号对齐四个探针，比较首位与后三位中位数。第 124 至 480 步有完整的四个位置，共 3,570 组。第 121 至 123 步仍计入预算。summary.csv 同时保留完整分组及无切换、无入队、四端点一致且四次同效率等级的子集。不得用子集替换全量结果或借移位、预热改变验收。

#### 复核跨更新的支撑查询

用 [perf_boundary.py](../../../Scripts/Validation/perf_boundary.py) 只读核验[第十四轮](../../../Saved/Reports/Tests/Performance/G28/G2814/G2814.md)正反序记录。指定新的输出目录。依赖本机原始采集路径、[原始清单](../../../Saved/Reports/Tests/Performance/G28/G2814/boundary.json)和同版五档重复批，移走原始输入会导致命令比对失败。先检查 16 次真实启动，再核对每次结束后 840 次 UE 更新的逐次回放。

~~~powershell
$base = "$PWD/Saved/Reports/Tests/Performance/G28"
& $py -I -B -X utf8 "$v/perf_boundary.py" "$base/G2814" "$base/G2811/Scale/Repeat" "$out/Boundary"
if ($LASTEXITCODE) { throw 'Boundary audit failed' }
~~~

runs.csv 保留实际轨迹预算。trials.csv 按帧号验证 8 个位置、轮换方案、计时连续性和支撑查询量。pairs.csv 将每个步号在前四位与后四位的两次出现配对，prior_us 表示前面额外执行四步时的查询时间，两次出现的先后取决于遍历方向。summary.csv 分视口和顺序比较第 121 至 480 步。仅第 1 对第 5 位横跨更新间隔，其余位置作对照。线程周期按同工作量相对 Base 比较，Duplicate 使用相同函数指针。另见[缓冲区复核](../../../Saved/Reports/Tests/Performance/G28/G2814/buffers.py)，从仓库根传入全新目录名，依赖原批 AuditA。核对 total_delta_us 时计入前置工作。全部回放只供归因，禁止借预处理改变正式计时或覆盖旧失败。

#### 同次计时与起止核心

从第六轮起，规模测试在原计时区间外记录起止逻辑处理器，保留原有全部文件。Windows 单处理器组用 [perf_placement.py](../../../Scripts/Validation/perf_placement.py) 在五档前保存拓扑，在 Focus 和 Dispatch 后复核。先分别运行各自的审计并保留退出码。此处仅检查记录对齐，不能替代预算判定。

~~~powershell
$placement="$v/perf_placement.py"
& $py -I -B -X utf8 $placement capture "$out/MachineBefore.json"
# 完成五档、Focus 和 Dispatch 后执行余下命令
& $py -I -B -X utf8 $placement capture "$out/MachineAfter.json"
& $py -I -B -X utf8 $placement audit "$out/MachineBefore.json" "$out/MachineAfter.json" $s "$out/Focus" "$out/Dispatch" "$out/Placement"
if ($LASTEXITCODE) { throw 'Check placement evidence' }
~~~

核对 runs.csv、dense.csv 和原始 Saved/scale-cores.csv 的步号、起止处理器、时钟与耗时。单、双视口各 415 次，其中规模三批 315 次、专项本版 36 次、原包和探针各 32 次。不同端点列为 changed，端点相同不能排除中途切换。不得扣减耗时。若因缺测重跑，按完整复核的 sources.json 取整批，保存原始失败。使用[第六轮数据](../../../Saved/Reports/Tests/Performance/G28/G2806/G2806.md)复算时取 Scale02、Focus 和 Dispatch6。双视口另见同轮 Low2 目录，核对 --quick_start 2、第二席骑手、input-{seat}.csv 命令及两份输入，独立审计见 ReviewedFocus。

第七轮起，Focus 采集与复算、Dispatch 的 run 和 audit、Placement 的 audit 均支持 --view low2，默认 low1。双视口另用全新 Low2 子目录，仍用同一批 Scale/Repeat 和五档前的处理器拓扑。保留独立退出码，双视口仍为单席模拟。按[第七轮命令](../../../Saved/Reports/Tests/Performance/G28/G2807/post.ps1)复算时使用同轮 Scale、Focus、Dispatch7，双视口用 Low2/Focus 和 Low2/Dispatch7。核对单视口待验与双视口首次普通启动 116.7 μs 超限。

dense.csv 以零起始序号记录每步相交的首末 CPU 采样区间。核对 run.json 时钟范围、trace.jsonl 连续性和 cpu.json 复算。按左闭右开区间计算重叠，整段外部进程 CPU 时间除以整段时长及逻辑处理器数。相邻步骤可能共享同一区间，禁止累加为逐步开销或据此归因到具体进程。

五档复算先核对 WorldScaleTests.cpp 完整摘要，再剥离固定位置的四段诊断，核对第五轮源码及 G11 的原计时与输入摘要。任一不符停止签收。复算第五轮必须保持历史失败，复算第六轮需保留双视口 112.5 μs 超限。

### 固定负载和表示

~~~powershell
$test="$v/perf_bridge.py"
& $py -I -B -X utf8 -u $test legacy "$out/Compare" --package $pkg --reference $ref --frozen $hist
& $py -I -B -X utf8 $test audit "$out/CompareAudit" --raw "$out/Compare"
& $py -I -B -X utf8 "$v/perf_attribution.py" "$out/Attribution" --raw "$out/Compare"
& $py -I -B -X utf8 -u $test runtime "$out/Runtime" --package $pkg --reference $ref --frozen $hist
& $py -I -B -X utf8 $test audit "$out/RuntimeAudit" --raw "$out/Runtime"
& $py -I -B -X utf8 "$v/perf_fixed_history.py" "$out/Transitions" --raw "$out/Compare" "$out/Runtime"
~~~

[旧格式与新格式](../../../Scripts/Validation/perf_bridge.py)都按 G13 判定和退出位。先用 prepare 替换 legacy 可只核对清单与投影。旧格式由 0027 生成，四批各 300 次，AA 与 AAReview 同版，AB 与 ABReview 对照 0025。正式路径 70、四种表示 280、同版组间 350 项分别查 Report/runtime.csv、matrix.csv、cross.csv。tracked.csv 保留 G11 的 7+27 项、G13 新增和新超限。按 evidence_id 查 Attribution 下逐对原值、配对差、背景负载与原始命令。新格式 runtime 仅抽取原顺序的 R，每批 60 次，共 70 项。保留旧包原格式，候选用当前身份格式。先核对 projection.csv 和每次启动的实际载荷，再逐步检查原生几何、材质、支撑与时钟。两组不能拼接计时。[逐版核对](../../../Scripts/Validation/perf_fixed_history.py)按 G13、G14、G15、G16 与集成版分列，保留时钟首差、块布局和整步计数。缺失与不可比较项单列，不能借历史数值判本次提速。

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
