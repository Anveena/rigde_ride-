#requires -Version 7.5
<#
.SYNOPSIS
List the last five completed Win64 builds and expired outputs. Use -Apply under code.lock to prune.
.DESCRIPTION
With -CompletedExperiment, inspect only the named data-only copy. Its parent
must still exist and the copy must match its manifest, including the game binary.
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [switch]$Apply,
    [ValidatePattern('^[\p{L}\d][\p{L}\d_.-]*$')]
    [string]$CompletedExperiment
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath "$PSScriptRoot/../..").Path
if (!$IsWindows -or !(Test-Path -LiteralPath "$root/RidgeRide.uproject" -PathType Leaf)) {
    throw 'Run inside the RidgeRide Windows project.'
}
if ($Apply) { & "$root/Scripts/Coordination/Get-CodeLock.ps1" -Heartbeat | Out-Null }
$unified = Join-Path $root 'Saved\Packages\Win64\Unified'
$experiments = Join-Path $root 'Saved\Packages\Win64\Experiments'
$stages = Join-Path $root 'Saved\Temp\Build'

function Assert-ProjectPath([string]$Path) {
    $full = [IO.Path]::GetFullPath($Path)
    if (!$full.StartsWith("$root\", [StringComparison]::OrdinalIgnoreCase)) { throw "Outside project: $Path" }
    for ($p = $full; $p -and $p -ne $root; $p = [IO.Path]::GetDirectoryName($p)) {
        if ([IO.File]::GetAttributes($p) -band [IO.FileAttributes]::ReparsePoint) { throw "Link: $p" }
    }
}

function Get-CompletedBuilds {
    Assert-ProjectPath $unified
    foreach ($directory in Get-ChildItem -LiteralPath $unified -Force -Directory) {
        Assert-ProjectPath $directory.FullName
        $package = $directory.FullName
        if (Test-Path -LiteralPath "$package\Windows\BuildInfo.json") {
            $package = Join-Path $package 'Windows'
        }
        $manifest = Join-Path $package 'BuildInfo.json'
        if (!(Test-Path -LiteralPath $manifest -PathType Leaf)) { continue }
        Assert-ProjectPath $manifest
        $info = Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json
        if ($info.Version -cne $directory.Name -or $info.BaseVersion) { throw "Mismatched build: $manifest" }
        # A failed contract write must never evict a good build.
        if ($info.Files.'RidgeRide/Maps/Scenes.pb' -and !$info.Files.'DataContract.pb') { continue }
        if ($info.Files.'DataContract.pb') { Assert-ProjectPath "$package\DataContract.pb" }
        foreach ($file in 'RidgeRide.exe','RidgeRide\Binaries\Win64\RidgeRide.exe','Manifest_UFSFiles_Win64.txt') {
            Assert-ProjectPath (Join-Path $package $file)
        }
        if (!$info.Files.'RidgeRide/Binaries/Win64/RidgeRide.exe') { throw "No game hash: $manifest" }
        [pscustomobject]@{
            Version = $directory.Name
            Folder = $directory.FullName
            Package = $package
            Completed = (Get-Item -LiteralPath $manifest).LastWriteTimeUtc
            Info = $info
        }
    }
}

function Get-ExpiredOutputs($Expired) {
    if (Test-Path -LiteralPath $experiments) {
        Assert-ProjectPath $experiments
        foreach ($item in Get-ChildItem -LiteralPath $experiments -Directory -Force) {
            Assert-ProjectPath $item.FullName
            $manifest = Join-Path $item.FullName 'BuildInfo.json'
            if (!(Test-Path -LiteralPath $manifest -PathType Leaf)) { continue }
            Assert-ProjectPath $manifest
            $info = Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json
            if ($info.BaseVersion -notin $Expired.Version) { continue }
            if ($info.Version -cne $item.Name -or !$info.Files.'RidgeRide/Binaries/Win64/RidgeRide.exe') {
                throw "Unexpected experiment: $manifest"
            }
            Assert-ProjectPath "$($item.FullName)\RidgeRide.exe"
            $item.FullName
        }
    }
    # Remove the archive last, so interrupted runs can find its dependent copies again.
    foreach ($build in $Expired) { $build.Folder }
}

function Assert-DisposableOutput([string]$Path) {
    $absolute = (Resolve-Path -LiteralPath $Path).Path
    if ($absolute -ne $Path -or [IO.Path]::GetDirectoryName($absolute) -notin @($unified,$stages,$experiments)) {
        throw "Not a direct build output: $Path"
    }
    Assert-ProjectPath $absolute
    foreach ($entry in Get-ChildItem -LiteralPath $absolute -Force -Recurse) {
        if (($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $entry.Extension -eq '.sav') {
            throw "Protected content: $($entry.FullName)"
        }
    }
    foreach ($process in Get-Process -Name 'RidgeRide*' -ErrorAction SilentlyContinue) {
        $image = $process.Path
        if (!$image -and $process.HasExited) { continue }
        if (!$image -or $image.StartsWith("$absolute\", [StringComparison]::OrdinalIgnoreCase)) {
            throw "Process in use: $($process.Id)"
        }
    }
}

$builds = @(Get-CompletedBuilds | Sort-Object Completed,Version -Descending)
$keep = @($builds | Select-Object -First 5)
$expired = @($builds | Select-Object -Skip 5)
if (!$keep.Count) { throw 'No completed builds' }
$pointer = Join-Path $unified 'current.txt'
Assert-ProjectPath $pointer
$current = (Resolve-Path -LiteralPath (Get-Content -LiteralPath $pointer -First 1)).Path
if ($current -notin $keep.Package) { throw 'current.txt does not point to one of the five newest builds' }
Write-Host "Keep: $($keep.Version -join ', ')"
if ($CompletedExperiment) {
    $copy = Join-Path $experiments $CompletedExperiment
    Assert-DisposableOutput $copy
    $info = Get-Content -LiteralPath "$copy\BuildInfo.json" -Raw | ConvertFrom-Json
    $base = @($builds | Where-Object Version -CEQ $info.BaseVersion)
    $binary = 'RidgeRide/Binaries/Win64/RidgeRide.exe'
    if ($CompletedExperiment.EndsWith('.') -or $info.Version -cne $CompletedExperiment -or
        $base.Count -ne 1 -or $info.Files.$binary -ne $base[0].Info.Files.$binary) {
        throw "Unverified experiment: $copy"
    }
    foreach ($entry in Get-ChildItem -LiteralPath $copy -Recurse -File -Force) {
        $name = [IO.Path]::GetRelativePath($copy,$entry.FullName).Replace('\','/')
        if ($name -eq 'BuildInfo.json') { continue }
        # data_update.py regenerates the selected scene launcher without a fixed spawn.
        if ($name -cmatch '^([A-Za-z0-9_]+)\.cmd$') {
            $launcher = @('@echo off','cd /d "%~dp0"',
                ('start "" "RidgeRide.exe" -UserDir="%~dp0Profile" --scene '+$Matches[1]+' --quick_start 1 %*'))
            if ([IO.File]::ReadAllText($entry.FullName) -ceq (($launcher -join "`r`n")+"`r`n")) { continue }
        }
        $expected = $info.Files.$name
        if (!$expected) {
            $original = Join-Path $base[0].Package $name
            Assert-ProjectPath $original
            $expected = (Get-FileHash -LiteralPath $original).Hash
        }
        if ((Get-FileHash -LiteralPath $entry.FullName).Hash -ne $expected) {
            throw "Changed experiment file: $name"
        }
    }
    if (!$Apply) { $copy; return }
    if ($PSCmdlet.ShouldProcess($copy, 'Remove verified data-only experiment')) {
        Assert-DisposableOutput $copy
        Remove-Item -LiteralPath $copy -Recurse -Force -ErrorAction Stop
    }
    return
}
function Test-ArchivedStage($Build, [string]$Stage) {
    # UAT creates Windows/ in the staging area. The archive also contains
    # generated maps, launchers and extra licence notices added after staging.
    Assert-DisposableOutput $Stage
    $windows = Join-Path $Stage 'Windows'
    if (@(Get-ChildItem -LiteralPath $Stage -Force).Count -ne 1 -or
        !(Test-Path -LiteralPath "$windows\RidgeRide.exe" -PathType Leaf)) { return $false }
    foreach ($file in Get-ChildItem -LiteralPath $windows -File -Recurse -Force) {
        $name = [IO.Path]::GetRelativePath($windows, $file.FullName)
        $copy = Join-Path $Build.Package $name
        if (!(Test-Path -LiteralPath $copy -PathType Leaf)) { return $false }
        Assert-ProjectPath $copy
        if ($name -ceq 'NOTICES.txt') {
            $original = [IO.File]::ReadAllText($file.FullName)
            if (![IO.File]::ReadAllText($copy).StartsWith($original, [StringComparison]::Ordinal)) { return $false }
        } elseif ((Get-FileHash -LiteralPath $file.FullName).Hash -ne (Get-FileHash -LiteralPath $copy).Hash) {
            return $false
        }
    }
    return $true
}

foreach ($build in $builds) {
    $stage = Join-Path $stages $build.Version
    if (!(Test-Path -LiteralPath $stage)) { continue }
    if (!(Test-ArchivedStage $build $stage)) {
        Write-Warning "Preserved unmatched stage: $stage"
        continue
    }
    if (!$Apply) { Write-Host "Archived stage: $stage"; continue }
    if ($PSCmdlet.ShouldProcess($stage, 'Remove verified staging copy')) {
        & "$root/Scripts/Coordination/Get-CodeLock.ps1" -Heartbeat | Out-Null
        Assert-DisposableOutput $stage
        Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction Stop
    }
}

if (!$expired.Count) { return }
foreach ($build in $keep) {
    $game = Join-Path $build.Package 'RidgeRide\Binaries\Win64\RidgeRide.exe'
    if ((Get-FileHash -LiteralPath $game).Hash -ne $build.Info.Files.'RidgeRide/Binaries/Win64/RidgeRide.exe') {
        throw "Retained game hash mismatch: $game"
    }
}
$targets = @(Get-ExpiredOutputs $expired)
foreach ($path in $targets) { Assert-DisposableOutput $path }
Write-Host "Expired builds: $($expired.Count), including dependencies: $($targets.Count) directories"
if (!$Apply) { $targets; return }
foreach ($path in $targets) {
    if ($PSCmdlet.ShouldProcess($path, 'Remove expired build output')) {
        & "$root/Scripts/Coordination/Get-CodeLock.ps1" -Heartbeat | Out-Null
        Assert-DisposableOutput $path
        Remove-Item -LiteralPath $path -Recurse -Force -ErrorAction Stop
    }
}
