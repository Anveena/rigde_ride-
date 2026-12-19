---
name: ridge-build-delivery
description: 为 RidgeRide 编译、Cook、组装完整包、轮转构建或交付独立试玩副本时使用。
---

# RidgeRide 构建与交付

在项目根用 PowerShell 7.5+，执行[锁协议](../../../AGENTS.md)。使用 Visual Studio 桌面 C++ 工具链和 Windows SDK。先核对 UE_59_ROOT、编译目标及未提交改动。构建、导入、组包和交付均持同一把锁。已有构建只需运行时查[启动参数](../../../Docs/Engineering/运行参数.md)。

## 选择产物

- 首次配置用 [Install-Tools.ps1](../../../Scripts/Protocol/Install-Tools.ps1)，默认安装在 `Saved/Work/Tools/Protocol`。引擎为 UE 5.9，默认使用引擎 Python 3.13。缺少 Saved/Maps/Alpes/Rush/Alpes.bin、Alpes.trails 或 Cutbank 接地层时先核对[制作依赖](../../../Docs/Maps/Alpes/Alpes.md)。
- [Build-Win64.ps1](../../../Scripts/Build/Build-Win64.ps1) 不带 -Package 只构建编辑器并刷新运行数据。仅改已 Cook 物件的布置时查 [数据验证](../ridge-world-data/SKILL.md)。新 UE 资源、源码、协议或 Cook 配置变化需完整构建。
- 完整构建为 Win64 Development。选择未使用的版本，失败即停止。构建前后分别记录磁盘余量和构建号，核对 current 指向本次产物和正式清单。

```powershell
$ErrorActionPreference = 'Stop'
$version = Get-Date -Format 'yyyyMMdd-HHmmss'
./Scripts/Build/Build-Win64.ps1 -Package -Version $version
$pkg = (Resolve-Path -LiteralPath (Get-Content Saved/Packages/Win64/Unified/current.txt -First 1)).Path
$info = Get-Content -LiteralPath "$pkg/BuildInfo.json" -Raw | ConvertFrom-Json
if ($info.Version -ne $version) { throw 'Unexpected build' }
./Scripts/Build/Read-WorldCatalog.ps1 -Directory "$pkg/RidgeRide/Maps"
```

## 轮转

每次成功完整组包后自动运行 [Keep-RecentBuilds.ps1](../../../Scripts/Build/Keep-RecentBuilds.ps1)。按最终 BuildInfo 写入时间保留最近五次，过期版本的派生数据实验随基包清理。已完成版本的 `Saved/Temp/Build/<版本>` 逐文件对照正式包，只有内容相同且原许可文本完整保留才清掉暂存。失败或内容不同的暂存留待核查。编译、纯数据更新、独立交付不占新名额。单独执行默认只预览，落实保留策略时持锁加 -Apply。检查指针、路径和进程，遇到存档、链接或异常构建先查明原因，勿强制绕过。保留独立试玩目录、源码、原始测试证据和基准样本。

## 验证与试玩

按[测试编号](../../../Docs/Testing/验收索引.md)选实际受影响的用例，完整回归见[玩法验证](../ridge-playtest/SKILL.md)。记录测试名、包路径、退出状态和报告。构建成功与用例通过分列。

用户需要试玩时，先确认当前构建仍是验过的版本。使用 [Publish-Playtest.ps1](../../../Scripts/Delivery/Publish-Playtest.ps1) 的 -Version 和 -Notes 给出全新目录名、操作和已知限制。该脚本将整个发行目录复制到 .user，排除旧 Profile 与 Saved，逐文件核对 SHA-256，再从副本执行 Delivery 套件。检查菜单、四场地、冰川单人入口和独立配置。失败保留现场，禁止覆盖、链接、共用存档或使用开发目录。成功或失败均按根协议交接。
