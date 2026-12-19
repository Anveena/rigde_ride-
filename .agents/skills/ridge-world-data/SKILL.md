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
