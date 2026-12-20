---
name: ridge-world-data
description: 处理 RidgeRide 的 Protobuf 工具链、世界消息负例、空平面和仅数据更新验证时使用。
---

# RidgeRide 世界数据与协议验证

从项目根按[协作协议](../../../AGENTS.md)持锁。运行时数据归属见[世界物件和接触](../../../Docs/Engineering/Architecture/世界物件和接触.md)。选择对应工作流，$py 为引擎 Python，$pkg 为已验证的完整包，$id 为新的字母数字批次名。每个外部命令检查退出码，失败即保留现场。

## 工具链与互读

首次配置跑 [Install-Tools.ps1](../../../Scripts/Protocol/Install-Tools.ps1)。使用引擎私有 Protobuf 库，protoc 30.0、头文件宏 6030000、Python protobuf 6.30.0 配套。检查[模块依赖](../../../Source/RidgeRide/RidgeRide.Build.cs)及[生成器](../../../Scripts/Protocol/generate.py)，不借用其他插件的头文件和库。版本不匹配、生成漂移与缺失依赖应被拒绝。

使用匹配的编辑器和程序执行 `./Scripts/Validation/Test-Protocol.ps1 -Package $pkg -Batch "${id}Probe"`，再用新批次加 -ObjectBlocks 验证分块。在当前正式读取路径检查版本、CRC、长度、截断、重复 ID、非法数值、错误引用、越界与未知块。负例只能破坏独立临时副本。确认诊断字段、退出请求和未建席位。

```powershell
& $py -I -B Scripts/Validation/test_runtime_messages.py $pkg "$out/Messages"
if ($LASTEXITCODE) { throw 'Runtime validation failed' }
& $py -I -B Scripts/Validation/test_world_boundary.py $pkg "$out/Boundary"
if ($LASTEXITCODE) { throw 'Boundary check failed' }
```

$out 设在 Saved/Reports 下的新目录。测试用冻结的 0014 七个文件摘要和 0022 十一条动作样本对照，不需要保留旧可执行文件。表示与去重差异另按[性能对照](../ridge-performance/SKILL.md)验证。

## 从空平面开始

在匹配完整包的工程上操作。每次更换示例中的 Plane01，防止复用工作目录和输出版本。

以下示例使用统一完整构建生成的基包。改动局限于 Saved/Temp/WorldData 下的独立工作目录。配置的场地 ID 和 World 路径必须配对，默认场地、模式及关卡保持原值。

```powershell
$package = Get-Content Saved/Packages/Win64/Unified/current.txt -First 1
$work = 'Saved/Temp/WorldData/Plane01'
New-Item -ItemType Directory -Path $work -ErrorAction Stop
New-Item -ItemType Directory -Path "$work/Config","$work/Assets/Maps/CollisionLab"
Copy-Item Config/RidgeScenes.json "$work/Config/"
@'
{
  "profile": {"minX": -1200, "endX": 29000, "halfWidth": 4200, "heightCm": 125, "surface": "Packed"},
  "spawn": {"xCm": 350, "yCm": 0, "yaw": 5}
}
'@ | Set-Content "$work/Assets/Maps/CollisionLab/World.json" -Encoding utf8
./Scripts/Build/Build-Win64.ps1 -DataOnly -BasePackage $package -Workspace $work -Scene CollisionLab -Version Plane01
```

从 `Saved/Packages/Win64/Experiments/Plane01/CollisionLab.cmd` 启动。双人用该包的 `RidgeRide.exe -UserDir="<该包独立目录>/Profile" --scene CollisionLab --quick_start 2`。实验入口不预选 Grass。原包启动脚本不变。

- 平面尺寸与出生坐标用厘米。高度取自 minX，选填 grade 为沿 X 的高差与水平距离之比，负值下坡。地表采用已有物理表里的地面类型。单人直达采用给定出生点，双人沿出生朝向的横向分别偏移 −190 和 +190 厘米，yaw 用度。可附加具名 spawns。训练配置仍需满足原有检查。
- 省略 objects 或写成相对路径 `"objects": "Placement/Objects.json"` 指向数组，空数组合法。记录只含 id、object、positionM、yaw，位置单位米。复制实验场物件时同时复制布置文件并调整地面高度，不能只拷贝路径。树、石、草、路肩、薄栏与桥沿用[物件定义](../../../Assets/WorldObjects/Definitions.json)。可在工作目录下提供同路径的独立定义表来拆分显示与接触。形状、外观绑定和材质继续由各自的共享目录提供。
- [统一入口](../../../Scripts/Build/Build-Win64.ps1)先核对生成物。[更新器](../../../Scripts/Build/data_update.py)用 [DataContract](../../../Protocol/Build/data_contract.proto) 核对完整包版本、协议、工具版本、代码、Cook 配置、登记表、物理表、程序、包容器、原始地图文件和已 Cook 环境资源的源文件摘要。清单来自本次 Cook 目录，容器按文件核对。校验用于发现误配，未做数字签名。
- 数据路径只编译选中场地，更新目录和该场地的非空显示、接触流。空流从实验包移除。完整复制其余文件，校验 BuildInfo.json 所列 SHA-256，成功才发布。保留原始 DataContract.pb 标识基包，实验版在 BuildInfo.json 记录 BaseVersion。输出目录不复用，统一 current.txt 不变。若复制中断，缺少 BuildInfo.json 的残留目录不能启动或交付。
- 缺已安装资源、UE 资源或 Cook 配置变化时停止并提示 Cook。协议、源码、编译工具或二进制不符时停止并提示完整构建。按[运行与交付](../ridge-build-delivery/SKILL.md)用新版本执行 `-Package`，修正依赖后再试。不会暗中改正式包或在仅数据更新中自动启动 UBT。正式包和实验包使用同一读取器，另验[消息兼容与负例](#工具链与互读)。

以 `& $py -I -B -u Scripts/Validation/test_plain_profile.py $pkg $id` 做端到端回归。检查同程序单人、分屏、固定坡、改名、出生点、增移物件及外观替换。错配 ID、非法引用、缺失 Cook 资源与原包被修改都应失败。实验副本保存在 Experiments，基包轮转时一同过期。


结束后保留报告。对本次自行创建且不再使用的副本，可以用 `./Scripts/Build/Keep-RecentBuilds.ps1 -CompletedExperiment <版本>` 核对基包、清单、启动器及文件哈希，确认只列出目标后持锁加 -Apply。不得清理其他会话正在使用的实验。

## 身份、名称池与容量

DATA-03 用两个经过清单核验的完整包，$ref 为旧格式 AllocG1406，$pkg 为候选，$py 为同一套引擎 Python。工具生成与 DATA-01 一致。先验证[物件源](../ridge-contact-qa/SKILL.md#按问题选测试)，构建后执行下列命令。以新批次运行，失败保留目录并检查首条差异。不要复用旧版游戏的用户目录。

~~~powershell
$v = 'Scripts/Validation'
$out = "$PWD/Saved/Reports/Tests/WorldData/G15/$(Get-Date -Format yyyyMMdd-HHmmss)"
New-Item -ItemType Directory $out -ErrorAction Stop
function Invoke-WorldCheck([string]$Tool,[string[]]$Arguments) {
    & $py -I -B -X utf8 -u "$v/$Tool.py" @Arguments
    if ($LASTEXITCODE) { throw "$Tool failed with $LASTEXITCODE" }
}
Invoke-WorldCheck test_world_identity @("$out/Identity",$pkg)
Invoke-WorldCheck test_world_spatial @($pkg,"$out/Spatial")
Invoke-WorldCheck test_world_capacity @($ref,"$out/Old","--legacy")
Invoke-WorldCheck test_world_capacity @($pkg,"$out/New")
Invoke-WorldCheck report_world_capacity @("$out/Old","$out/New","$out/Comparison","--verify-codec",$pkg)
Invoke-WorldCheck test_world_authoring @($pkg,"$out/Authored")
~~~

- [身份](../../../Scripts/Validation/test_world_identity.py)可只传报告目录做制作源快查。传包时核对 contacts.csv 和每例 ContactKey，两个同型桥墩按几何中心识别。检查顺序、换外观、插入及跨块移动，旧格式派生映射见 legacy 与 migrated。冲突、重复或无法消歧都应拒绝。
- [空间](../../../Scripts/Validation/test_world_spatial.py)检查单体覆盖、粗格引用、朝上面和细格的原边界。按 game.log 的 Spatial 行复核引用、查询次数、候选数、父格回退及桥路接缝。必需预算不足时应拒绝，原始索引保持不变。
- [容量](../../../Scripts/Validation/test_world_capacity.py)的 fixture 可按 mode、value 和包内 mesh 重建。G18、G21 用 numeric 和 letters 各一百万件，G19 用 LIMITS 的三档、长桥与跨块样本。--only 后接 mode 只做定位。results.csv 的 names 和 nameBytes 是定义建成后到完成实例装配的 FName 增量，两类百万件都须为零。mapBytes 包括实例索引、文本和部件名表，peakBytes 为装配结束时进程历史工作集峰值，runPeak 为结束采样值。检查退出请求、错误字段、无 RidgeReady 和基包哈希。
- [重算](../../../Scripts/Validation/report_world_capacity.py)核对两批共同输入摘要和成功样本的原生审计，--verify-codec 另做 Python 读回。资源超支样本线格式合法，运行时必须拒绝。[合并压力](../../../Scripts/Validation/test_world_authoring.py)从临时 JSON 走正式编译、磁盘分块和装配。按[世界契约](../../../Docs/Engineering/Architecture/世界物件和接触.md#物件标识与容量)解释保留边界。
- [五档](../ridge-performance/SKILL.md#选用例)用 --legacy 为两版生成同字节旧格式，先做原 105 组严格对照。候选另去掉 --legacy 跑新格式，单独汇总，再对照同负载的原生摘要、逐步状态和查询。不得拿两种编码比较字节相等。后台 CPU、波动与相对回退按性能技能分列。

[跨格式复算](../../../Scripts/Validation/report_capacity_scale.py)需要旧包五档报告 $base、候选旧格式报告 $legacy 和候选新格式报告 $modern。每份都先用 report_world_scale.py 汇总，旧格式两份另跑原脚本的双目录严格比较。保留固定种子和每组一次的 105 组矩阵。正式计时前单独执行第一条，检查去掉身份字段并重算块与总 CRC 后六十份载荷能否恢复旧字节。两种格式都跑完再执行第二条。

~~~powershell
Invoke-WorldCheck report_capacity_scale @($base,"$out/Projection","--prepare",$pkg)
Invoke-WorldCheck report_capacity_scale @($base,"$out/Projection","--compare",$legacy,$modern)
~~~

检查 projection.csv、equal.csv 和 observations.csv。每组状态、原生摘要、查询、显示及各自绝对预算分别判定。四种历史表示另按[编码与分块](../ridge-performance/SKILL.md#选用例)跑 test_world_trial.py --compact，核对显式空表、无流和非空样本。
