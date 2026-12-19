[CmdletBinding()]
param([Parameter(Mandatory)][string]$Version,[Parameter(Mandatory)][string]$Notes)
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../..").Path
& "$root/Scripts/Coordination/Get-CodeLock.ps1" -Heartbeat | Out-Null
if ($Version -notmatch '^[\p{L}\d][\p{L}\d_.-]*$' -or $Version.EndsWith('.')) { throw 'Invalid version' }
$source=Get-Content -LiteralPath "$root/Saved/Packages/Win64/Unified/current.txt" -First 1
$source=(Resolve-Path -LiteralPath $source).Path
if (!$source.StartsWith("$root\Saved\Packages\Win64\Unified\",[StringComparison]::OrdinalIgnoreCase)) {throw 'Unexpected package root'}
$dest="$root/.user/$Version"
if (Test-Path -LiteralPath $dest) { throw "Never overwrite $dest" }
$null=[IO.Directory]::CreateDirectory("$root/.user")
if ((Get-Item -Force "$root/.user").LinkType) { throw 'Delivery root is a link' }
if (Get-ChildItem -LiteralPath $source -Recurse -Force -Attributes ReparsePoint) { throw 'Package contains links' }
New-Item -ItemType Directory -Path $dest -ErrorAction Stop | Out-Null
# Only the binary distribution belongs to the copy. Never carry over play sessions.
& robocopy $source $dest /E /COPY:DAT /R:1 /W:1 /XJ /XD Profile Saved /NFL /NDL /NJH /NJS /NP
if ($LASTEXITCODE -gt 7) { throw "Copy failed $LASTEXITCODE" }
foreach ($file in Get-ChildItem -LiteralPath $source -File -Recurse -Force) {
    $name=[IO.Path]::GetRelativePath($source,$file.FullName)
    if ($name -match '(^|[\\/])(Profile|Saved)[\\/]') { continue }
    if ((Get-FileHash -LiteralPath $file.FullName).Hash -ne (Get-FileHash -LiteralPath "$dest/$name").Hash) {
        throw "Copy mismatch: $name"
    }
}
# The shared launcher also runs from Scripts/Run. A damaged playtest must
# stop instead of resolving the developer's current build or its profile.
$launcher="$dest/Start-Game.ps1"
$original=[IO.File]::ReadAllText($launcher)
$fallback='$install=Get-Content "$PSScriptRoot/../../Saved/Packages/Win64/Unified/current.txt" -First 1'
$portable=$original.Replace($fallback, "throw 'Missing RidgeRide.exe in this playtest.'")
if ($portable -match 'Saved[\\/]Packages|current\.txt') { throw 'Unexpected development path in launcher' }
if ($portable -cne $original) {
    [IO.File]::WriteAllText($launcher,$portable)
    if ([IO.File]::ReadAllText($launcher) -cne $portable) { throw 'Launcher write failed' }
}
@"
# $Version

$Notes

- Start.cmd 进入菜单。Start-Duo.cmd 直达冰川双人分屏。Alpes、RideLab、StylePark 同名 cmd 单人直达。
- CollisionLab.cmd 单人模型碰撞测试。左右方括号切换测试项，Home 重试，Insert 切换模型、叠加线框、仅碰撞。红色实体、绿色阻力区、青色可骑面。
- Start-Debug.cmd 从森林出发并记录输入。PgUp 切换诊断，PgDn 翻页，F10 导出最近五秒。
- 双人示例　RidgeRide.exe --scene Alpes --quick_start 2 --enable_debug_hud 1
- 运行记录在本包 Profile 或 RidgeRide/Saved 下。复现时一起提供 BuildInfo.json 和 Reports/Tests/Ride 中的对应目录。
"@ | Set-Content -Encoding utf8 -LiteralPath "$dest/测试说明.md"
& "$root/Scripts/Validation/Test-Unified.ps1" -Package $dest -Suite Delivery -Batch "Delivery-$(Get-Date -Format yyyyMMdd-HHmmss)"
Write-Host "Delivered $dest"
