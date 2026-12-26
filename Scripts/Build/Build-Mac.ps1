#requires -Version 7.5
[CmdletBinding()]
param([string]$EngineRoot=$env:UE_59_ROOT,[switch]$Package,
      [string]$Version=(Get-Date -Format 'yyyyMMdd-HHmmss'))
$ErrorActionPreference='Stop'
if (!$IsMacOS) { throw 'Run Build-Mac.ps1 on macOS with UE 5.9 and Xcode.' }
$root=(Resolve-Path "$PSScriptRoot/../..").Path
& "$root/Scripts/Coordination/Get-CodeLock.ps1" -Heartbeat | Out-Null
if (!$EngineRoot) { throw 'Set UE_59_ROOT or pass -EngineRoot.' }
$engine=(Resolve-Path -LiteralPath "$EngineRoot/Engine").Path
$ue=Get-Content -Raw -LiteralPath "$engine/Build/Build.version" | ConvertFrom-Json
if ($ue.MajorVersion -ne 5 -or $ue.MinorVersion -ne 9) { throw 'UE 5.9 required.' }
$project="$root/RidgeRide.uproject"
$batch="$engine/Build/BatchFiles"
$python=& "$PSScriptRoot/Get-EnginePython.ps1" -EngineRoot $EngineRoot
$editor="$engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor"
if ($Version -notmatch '^[a-zA-Z0-9_-]+$') { throw 'Invalid version' }
$unified="$root/Saved/Packages/Mac/Unified"
$archive="$unified/$Version"
$stage="$root/Saved/Temp/Build/Mac/$Version"
if ($Package -and ((Test-Path -LiteralPath $archive) -or (Test-Path -LiteralPath $stage))) {
    throw "Package or staging directory already exists for $Version"
}
& /usr/bin/xcrun --find metal
if ($LASTEXITCODE) { throw 'Xcode Metal toolchain required.' }
& $python -I -B "$root/Scripts/Protocol/generate.py" $engine
if ($LASTEXITCODE) { throw 'Protocol generation failed' }
$data="$root/Saved/Maps/UnifiedPB"
$null=[IO.Directory]::CreateDirectory($data)
& $python -I -B "$PSScriptRoot/data_update.py" prepare $engine $data
if ($LASTEXITCODE) { throw 'Loadout compilation failed' }
& /bin/bash "$batch/Mac/Build.sh" RidgeRideEditor Mac Development "-Project=$project" -WaitMutex -NoHotReload
if ($LASTEXITCODE) { throw "Editor build failed $LASTEXITCODE" }
& $python -B "$PSScriptRoot/verify_maps.py" $data --prepare $editor
if ($LASTEXITCODE) { throw 'Terrain validation failed' }
$catalog=& "$PSScriptRoot/Read-WorldCatalog.ps1" -Directory $data -Python $python
if (!$Package) {
    Write-Host "Ready: & '$editor' '$project' -game"
    return
}
& "$root/Scripts/Coordination/Get-CodeLock.ps1" -Heartbeat | Out-Null
$levels=($catalog.scenes.level | Sort-Object -Unique) -join '+'
$source=Get-Content -Raw -LiteralPath "$root/Config/RidgeScenes.json" | ConvertFrom-Json
$cookDirs=& "$PSScriptRoot/Get-CookDirectories.ps1" -Source $source
$flags=@('-platform=Mac','-clientconfig=Development','-nop4','-utf8output','-unattended',
    '-build','-ubtargs=-WaitMutex','-cook','-AdditionalCookerOptions=-SkipZenStore',
    "-map=$levels","-cookdir=$cookDirs",'-stage','-pak','-iostore',"-stagingdirectory=$stage")
& /bin/bash "$batch/RunUAT.sh" BuildCookRun "-project=$project" @flags
if ($LASTEXITCODE) { throw "Mac BuildCookRun failed $LASTEXITCODE" }
# UE 5.9 PostStagingFileCopy assembles a runnable Xcode bundle in the stage root.
if (Select-String -LiteralPath "$stage/Mac/Manifest_UFSFiles_Mac.txt" -Pattern 'DownhillStudy|[/\\]Research[/\\]|[/\\]Developers[/\\]' -Quiet) {
    throw 'Development-only content in staging manifest'
}
$app="$archive/RidgeRide.app"
$content="$app/Contents/UE"
$exe="$app/Contents/MacOS/RidgeRide"
$null=New-Item -ItemType Directory -Path $archive
[IO.Directory]::Move("$stage/Mac/RidgeRide.app",$app)
$paks="$content/RidgeRide/Content/Paks"
foreach ($path in $exe,"$paks/RidgeRide-Mac.utoc","$paks/RidgeRide-Mac.ucas") {
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) { throw "Missing $path" }
}
$maps=@('Scenes.pb') + $catalog.files
$null=[IO.Directory]::CreateDirectory("$content/RidgeRide/Maps")
foreach ($file in $maps) { Copy-Item -LiteralPath "$data/$file" -Destination "$content/RidgeRide/Maps" }
Copy-Item -LiteralPath "$data/Loadouts.pb" -Destination "$content/RidgeRide"
Copy-Item -LiteralPath "$root/Scripts/Run/Start-Game.ps1" -Destination $archive
foreach ($notice in 'Protobuf_License.txt','abseil_cpp_v20240722.0.license','utf8_range.license','Zlib_License.txt') {
    $license=Get-Content -Raw -LiteralPath "$engine/Source/ThirdParty/Licenses/$notice"
    Add-Content -LiteralPath "$content/NOTICES.txt" -Value "`n$notice`n$license" -Encoding utf8
}
$hashes=[ordered]@{}
$files=@('NOTICES.txt','RidgeRide/Loadouts.pb') + @($maps | ForEach-Object { "RidgeRide/Maps/$_" })
$files+=@(Get-ChildItem -LiteralPath $paks -File | ForEach-Object { "RidgeRide/Content/Paks/$($_.Name)" })
foreach ($file in $files) { $hashes[$file]=(Get-FileHash -LiteralPath "$content/$file").Hash }
$info=@{Version=$Version; Commit=(git -C $root rev-parse HEAD); Dirty=[bool](git -C $root status --porcelain)
    Engine="$($ue.MajorVersion).$($ue.MinorVersion).$($ue.PatchVersion)"; Configuration='Development'
    Platform='Mac'; PreSignExecutableSHA256=(Get-FileHash -LiteralPath $exe).Hash; Files=$hashes}
$info | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath "$content/BuildInfo.json.partial" -Encoding utf8
& $python -I -B "$PSScriptRoot/data_update.py" record $engine $content
if ($LASTEXITCODE) { throw 'Mac data contract creation failed' }
# Seal the final loose payload, including BuildInfo. Never write profiles inside the bundle.
& /usr/bin/codesign --force --sign - --preserve-metadata=identifier,entitlements,flags $app
if ($LASTEXITCODE) { throw 'Local signing failed' }
# Smoke checks the final signature, file hashes, Metal and all scenes before publication.
& "$root/Scripts/Validation/Test-Unified.ps1" -Package $archive -Suite Smoke -Batch "Mac-$Version"
& "$root/Scripts/Coordination/Get-CodeLock.ps1" -Heartbeat | Out-Null
Set-Content -LiteralPath "$archive/RidgeRide.sha256" -Value (Get-FileHash -LiteralPath $exe).Hash
Set-Content -LiteralPath "$unified/current.txt" -Value $archive -Encoding utf8
Write-Host "Ready: $app"
& "$PSScriptRoot/Keep-RecentMacBuilds.ps1" -Apply
