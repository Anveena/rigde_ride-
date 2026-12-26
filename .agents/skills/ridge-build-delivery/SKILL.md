---
name: ridge-build-delivery
description: 为 RidgeRide 编译、Cook、组装完整包、轮转构建或交付独立试玩副本时使用。
---

# RidgeRide 构建与交付

在项目根用 PowerShell 7.5+，执行[锁协议](../../../AGENTS.md)。Win64 使用 Visual Studio 桌面 C++ 工具链和 Windows SDK，Mac 使用 Xcode 与 Metal 工具链。先核对 UE_59_ROOT、编译目标及未提交改动。构建、导入、组包和交付均持同一把锁。已有构建只需运行时查[启动参数](../../../Docs/Engineering/运行参数.md)。

## 选择产物

- 首次配置用 [Install-Tools.ps1](../../../Scripts/Protocol/Install-Tools.ps1)，默认安装在 `Saved/Work/Tools/Protocol`。引擎为 UE 5.9，默认使用引擎 Python 3.13。缺少 Saved/Maps/Alpes/Rush/Alpes.bin、Alpes.trails 或 Cutbank 接地层时先核对[制作依赖](../../../Docs/Maps/Alpes/Alpes.md)。
- [Build-Win64.ps1](../../../Scripts/Build/Build-Win64.ps1) 不带 -Package 只构建编辑器并刷新运行数据。仅改已 Cook 物件的布置时查 [数据验证](../ridge-world-data/SKILL.md)。新 UE 资源、源码、协议或 Cook 配置变化需完整构建。
- 以下为 Win64 Development。选择未使用的版本，失败即停止。构建前后分别记录磁盘余量和构建号，核对 current 指向本次产物和正式清单。

```powershell
$ErrorActionPreference = 'Stop'
$version = Get-Date -Format 'yyyyMMdd-HHmmss'
./Scripts/Build/Build-Win64.ps1 -Package -Version $version
$pkg = (Resolve-Path -LiteralPath (Get-Content Saved/Packages/Win64/Unified/current.txt -First 1)).Path
$info = Get-Content -LiteralPath "$pkg/BuildInfo.json" -Raw | ConvertFrom-Json
if ($info.Version -ne $version) { throw 'Unexpected build' }
./Scripts/Build/Read-WorldCatalog.ps1 -Directory "$pkg/RidgeRide/Maps"
```

## macOS 本机开发

在 Apple Silicon Mac 上使用 UE 5.9 Mac 安装和匹配的 Xcode。用 `xcrun --find metal` 检查工具链，按[资产版本](../../../Docs/Engineering/工程与架构.md#git-与资产版本)恢复 DVC 资源，备齐上面的 Alpes 烘焙数据。各平台独立安装协议工具，不复制 Windows 的 Saved/Work、Binaries 或 Intermediate。若引擎 Python 路径不同，设置 PYTHON_EXE 指向本机 Python 3.13。

在已持锁的 pwsh 会话中运行。按实际位置修改引擎路径，首次安装后省略安装命令。

```powershell
$ErrorActionPreference = 'Stop'
$env:UE_59_ROOT = '/Users/Shared/Epic Games/UE_5.9'
./Scripts/Protocol/Install-Tools.ps1
./Scripts/Build/Build-Mac.ps1
& "$env:UE_59_ROOT/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor" "$PWD/RidgeRide.uproject" -game
```

需要独立 Development 包时直接用下列命令。[Build-Mac.ps1](../../../Scripts/Build/Build-Mac.ps1) 包含编辑器构建与场地烘焙。Cook 后将地图、装备和清单放入 RidgeRide.app/Contents/UE，再签名。包内清单绑定重签前程序和资源，包外 RidgeRide.sha256 记录最终程序。测试包含签名、文件指纹、Metal、菜单和四场地单人与分屏组合。Smoke 通过才更新 current.txt。

```powershell
$version = Get-Date -Format 'yyyyMMdd-HHmmss'
./Scripts/Build/Build-Mac.ps1 -Package -Version $version
$pkg = Get-Content Saved/Packages/Mac/Unified/current.txt -First 1
./Scripts/Validation/Test-LaunchOptions.ps1 -Package $pkg -Batch "MacLaunch-$version"
./Scripts/Run/Start-Game.ps1
```

Mac 包仅本机签名，尚未公证。仅数据更新、下文的独立试玩发布脚本和 Windows 专项性能探针仍限 Win64。首次实机验证应保留 Xcode、UE 版本、芯片和 Saved/Reports/Tests/Unified 下的日志，另验键盘、双手柄和实际画面。

## 轮转

Mac 完整包按签名验证及 Smoke 后写出的校验文件时间，由 [Keep-RecentMacBuilds.ps1](../../../Scripts/Build/Keep-RecentMacBuilds.ps1) 独立保留最近五次。

Win64 成功完整组包后自动运行 [Keep-RecentBuilds.ps1](../../../Scripts/Build/Keep-RecentBuilds.ps1)。按最终 BuildInfo 写入时间保留最近五次，过期版本的派生数据实验随基包清理。已完成版本的 `Saved/Temp/Build/<版本>` 逐文件对照正式包，只有内容相同且原许可文本完整保留才清掉暂存。失败或内容不同的暂存留待核查。编译、纯数据更新、独立交付不占新名额。单独执行默认只预览，落实保留策略时持锁加 -Apply。检查指针、路径和进程，遇到存档、链接或异常构建先查明原因，勿强制绕过。保留独立试玩目录、源码、原始测试证据和基准样本。

## 验证与试玩

按[测试编号](../../../Docs/Testing/验收索引.md)选实际受影响的用例，完整回归见[玩法验证](../ridge-playtest/SKILL.md)。记录测试名、包路径、退出状态和报告。构建成功与用例通过分列。

用户需要试玩时，先确认当前构建仍是验过的版本。使用 [Publish-Playtest.ps1](../../../Scripts/Delivery/Publish-Playtest.ps1) 的 -Version 和 -Notes 给出全新目录名、操作和已知限制。该脚本将整个发行目录复制到 .user，排除旧 Profile 与 Saved，逐文件核对 SHA-256，再从副本执行 Delivery 套件。检查菜单、四场地、冰川单人入口和独立配置。失败保留现场，禁止覆盖、链接、共用存档或使用开发目录。成功或失败均按根协议交接。
