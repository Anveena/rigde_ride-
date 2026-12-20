[CmdletBinding()]
param([string]$EngineRoot=$env:UE_59_ROOT,[switch]$Package,
      [switch]$DataOnly,[string]$BasePackage,[string]$Workspace,[string]$Scene,[switch]$Loadouts,
      [string]$Version=(Get-Date -Format 'yyyyMMdd-HHmmss'))
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../..").Path
& "$root/Scripts/Coordination/Get-CodeLock.ps1" -Heartbeat | Out-Null
if (!$EngineRoot) { throw 'Set UE_59_ROOT or pass -EngineRoot.' }
$EngineRoot=(Resolve-Path -LiteralPath $EngineRoot).Path
$engine="$EngineRoot/Engine"
$ue=Get-Content -Raw "$engine/Build/Build.version" | ConvertFrom-Json
if ($ue.MajorVersion -ne 5 -or $ue.MinorVersion -ne 9) { throw 'UE 5.9 required.' }
$project="$root/RidgeRide.uproject"
$batch="$engine/Build/BatchFiles"
if ($Version -notmatch '^[\p{L}\d][\p{L}\d_.-]*$' -or $Version.EndsWith('.')) { throw 'Invalid version' }
$archive="$root/Saved/Packages/Win64/Unified/$Version"
if ($Package -and (Test-Path -LiteralPath $archive)) { throw "Version already exists: $archive" }
$python=if ($env:PYTHON_EXE) {$env:PYTHON_EXE} else {"$engine/Binaries/ThirdParty/Python3/3.13/Win64/python.exe"}
if ($DataOnly) {
    if ($Package -or !$BasePackage -or !$Workspace -or !([bool]$Scene -xor [bool]$Loadouts)) {
        throw 'Use -DataOnly -BasePackage <full package> -Workspace <Saved/Temp/...> -Version <new ID> with exactly one of -Scene <original ID> or -Loadouts, without -Package'
    }
    & $python -I -B "$root/Scripts/Protocol/generate.py" $engine --check
    if ($LASTEXITCODE) { throw 'Protocol or tool mismatch, full code rebuild required' }
    if ($Loadouts) {
        & $python -I -B "$PSScriptRoot/data_update.py" loadouts $engine $BasePackage $Workspace $Version
    } else {
        & $python -I -B "$PSScriptRoot/data_update.py" update $engine $BasePackage $Workspace $Scene $Version
    }
    if ($LASTEXITCODE) { throw 'Data update rejected' }
    return
}
if ($BasePackage -or $Workspace -or $Scene -or $Loadouts) { throw 'Experiment options require -DataOnly' }
& $python -I -B "$root/Scripts/Protocol/generate.py" $engine
if ($LASTEXITCODE) { throw 'Protocol generation failed before compilation' }
$data="$root/Saved/Maps/UnifiedPB"
$null=[IO.Directory]::CreateDirectory($data)
& $python -I -B "$PSScriptRoot/data_update.py" prepare $engine $data
if ($LASTEXITCODE) { throw 'Loadout compilation failed' }
& "$batch/Build.bat" RidgeRideEditor Win64 Development "-Project=$project" -WaitMutex -NoHotReload
if ($LASTEXITCODE) { throw "Editor build failed $LASTEXITCODE" }
& $python -B "$PSScriptRoot/verify_maps.py" $data --prepare "$engine/Binaries/Win64/UnrealEditor-Cmd.exe"
if ($LASTEXITCODE) { throw "Terrain validation failed" }
$catalog=& "$PSScriptRoot/Read-WorldCatalog.ps1" -Directory $data -Python $python
$maps=@('Scenes.pb') + $catalog.files
$levels=($catalog.scenes.level | Sort-Object -Unique) -join '+'
if (!$Package) { return }
& "$root/Scripts/Coordination/Get-CodeLock.ps1" -Heartbeat | Out-Null
$stage="$root/Saved/Temp/Build/$Version"
if (Test-Path -LiteralPath $stage) { throw "Staging directory already exists: $stage" }
$vehicles="$root/Content/RidgeRide/Vehicles"
$source=Get-Content -Raw -LiteralPath "$root/Config/RidgeScenes.json" | ConvertFrom-Json
$libraries=@("$root/Content/RidgeRide/Environment") + @($source.scenes | Where-Object library | ForEach-Object { "$root/Content/"+$_.library.Substring(6) })
$terrainFolders=foreach ($entry in $source.scenes | Where-Object environment) {
    $plan=Get-Content -Raw -LiteralPath "$root/$($entry.environment)" | ConvertFrom-Json
    foreach ($asset in @($plan.terrainMaterial)+@($plan.materialOverrides.psobject.Properties.Value)) {
        if ($asset) { Split-Path -Parent ("$root/Content/"+$asset.Substring(6)) }
    }
}
$cookDirs=(@("$vehicles/Bikes","$vehicles/Snowboards","$vehicles/Skis") + @(@($libraries)+@($terrainFolders) | Sort-Object -Unique)) -join '+'
$debugSpawn=if ($source.debugSpawn) { $source.debugSpawn } else { 'Start' }
$flags=@('-platform=Win64','-clientconfig=Development','-nop4','-utf8output','-unattended',
    '-build','-ubtargs=-WaitMutex','-cook','-AdditionalCookerOptions=-SkipZenStore',
    "-map=$levels",
    "-cookdir=$cookDirs",'-stage','-pak','-iostore','-prereqs',
    "-stagingdirectory=$stage",'-archive',"-archivedirectory=$archive")
& "$batch/RunUAT.bat" BuildCookRun "-project=$project" @flags
if ($LASTEXITCODE) { throw "Unified BuildCookRun failed $LASTEXITCODE" }
if (Test-Path "$archive/Windows/RidgeRide.exe") { $archive="$archive/Windows" }
foreach ($file in 'RidgeRide.exe','RidgeRide/Binaries/Win64/RidgeRide.exe','RidgeRide/Content/Paks/RidgeRide-Windows.utoc') {
    if (!(Test-Path "$archive/$file" -PathType Leaf)) { throw "Missing $file" }
}
if (Select-String -Path "$archive/Manifest_UFSFiles_Win64.txt" -Pattern 'DownhillStudy|/Research/|\\Research\\' -Quiet) {
    throw 'Research content in staging manifest'
}
$dst="$archive/RidgeRide/Maps"
$null=[IO.Directory]::CreateDirectory($dst)
foreach ($file in $maps) { Copy-Item -LiteralPath "$data/$file" -Destination $dst }
Copy-Item -LiteralPath "$data/Loadouts.pb" -Destination "$archive/RidgeRide"
$redist='Extras/Redist/en-us/GameInputRedist.msi'
$null=[IO.Directory]::CreateDirectory("$archive/Engine/Extras/Redist/en-us")
Copy-Item -LiteralPath "$engine/$redist" -Destination "$archive/Engine/$redist" -Force
Copy-Item "$root/Scripts/Run/Start-Game.ps1" $archive
$notices=@('Protobuf_License.txt','abseil_cpp_v20240722.0.license','utf8_range.license','Zlib_License.txt')
foreach ($notice in $notices) {
    $license=Get-Content -Raw -LiteralPath "$engine/Source/ThirdParty/Licenses/$notice"
    Add-Content -LiteralPath "$archive/NOTICES.txt" -Value "`n$notice`n$license" -Encoding utf8
}
foreach ($name in @('Start','Start-Debug','Start-Duo') + $catalog.scenes.id) {
    $options=switch ($name) {
        'Start' {''}
        'CollisionLab' {"--scene $name --spawn Grass --quick_start 1 --enable_debug_hud 1 --debug_page contact --initial_speed 45"}
        'Start-Duo' {"--scene $($catalog.default) --quick_start 2"}
        'Start-Debug' {"--scene $($catalog.default) --spawn $debugSpawn --quick_start 1 --enable_debug_hud 1 --record 1"}
        default {"--scene $name --quick_start 1"}
    }
    @('@echo off','cd /d "%~dp0"',('start "" "RidgeRide.exe" -UserDir="%~dp0Profile" '+$options+' %*')) |
        Set-Content -Encoding ascii "$archive/$name.cmd"
}
$hashes=[ordered]@{}
foreach ($file in @('RidgeRide.exe','RidgeRide/Binaries/Win64/RidgeRide.exe','NOTICES.txt','RidgeRide/Loadouts.pb')+@(Get-ChildItem "$archive/RidgeRide/Content/Paks" -File | ForEach-Object {"RidgeRide/Content/Paks/$($_.Name)"})+@($maps | ForEach-Object {"RidgeRide/Maps/$_"})) {
    $hashes[$file]=(Get-FileHash "$archive/$file").Hash
}
$info=@{Version=$Version; Commit=(git -C $root rev-parse HEAD); Dirty=[bool](git -C $root status --porcelain);
    Engine="$($ue.MajorVersion).$($ue.MinorVersion).$($ue.PatchVersion)"; Configuration='Development'; Files=$hashes
}
$info | ConvertTo-Json -Depth 4 | Set-Content -Encoding utf8 "$archive/BuildInfo.json.partial"
& $python -I -B "$PSScriptRoot/data_update.py" record $engine $archive
if ($LASTEXITCODE) { throw 'Data contract creation failed' }
Set-Content -Encoding utf8 "$root/Saved/Packages/Win64/Unified/current.txt" $archive
Write-Host "Ready: $archive"
& "$PSScriptRoot/Keep-RecentBuilds.ps1" -Apply
