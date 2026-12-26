#requires -Version 7.5
[CmdletBinding(SupportsShouldProcess)]
param([switch]$Apply)
$ErrorActionPreference='Stop'
if (!$IsMacOS) { throw 'Mac packages must be verified on macOS.' }
$root=(Resolve-Path -LiteralPath "$PSScriptRoot/../..").Path
$unified="$root/Saved/Packages/Mac/Unified"
if ($Apply) { & "$root/Scripts/Coordination/Get-CodeLock.ps1" -Heartbeat | Out-Null }
foreach ($path in "$root/Saved","$root/Saved/Packages","$root/Saved/Packages/Mac",$unified,"$unified/current.txt") {
    if ((Get-Item -LiteralPath $path -Force).LinkType) { throw "Linked path: $path" }
}
$builds=foreach ($dir in Get-ChildItem -LiteralPath $unified -Directory) {
    if ($dir.LinkType) { throw "Linked directory: $dir" }
    $path=$dir.FullName
    # Only a successfully tested archive has a final executable checksum.
    if (!(Test-Path -LiteralPath "$path/RidgeRide.sha256" -PathType Leaf)) { continue }
    $app="$path/RidgeRide.app"
    $info=Get-Content -Raw -LiteralPath "$app/Contents/UE/BuildInfo.json" | ConvertFrom-Json
    if ($info.Platform -cne 'Mac' -or $info.Version -cne $dir.Name -or !$info.Files.'DataContract.pb' -or
        (Get-FileHash -LiteralPath "$app/Contents/MacOS/RidgeRide").Hash -cne (Get-Content -LiteralPath "$path/RidgeRide.sha256" -First 1)) {
        throw "Unexpected Mac build: $path"
    }
    Get-Item -LiteralPath "$path/RidgeRide.sha256"
}
$ordered=@($builds | Sort-Object LastWriteTimeUtc -Descending)
$current=Get-Content -LiteralPath "$unified/current.txt" -First 1
if ($current -cnotin @($ordered | Select-Object -First 5 -ExpandProperty DirectoryName)) { throw 'Invalid current Mac build' }
foreach ($marker in $ordered | Select-Object -Skip 5) {
    $path=$marker.DirectoryName
    if (!$Apply) { $path; continue }
    if (!$PSCmdlet.ShouldProcess($path,'Remove expired Mac package')) { continue }
    & "$root/Scripts/Coordination/Get-CodeLock.ps1" -Heartbeat | Out-Null
    if ($marker.Directory.Parent.FullName -cne $unified -or $path -ceq $current -or
        (Get-ChildItem -LiteralPath $path -Force | Where-Object Name -CNotIn 'RidgeRide.app','Start-Game.ps1','RidgeRide.sha256') -or
        (Get-ChildItem -LiteralPath $path -Force -Recurse | Where-Object { $_.LinkType -or $_.Extension -eq '.sav' }) -or
        (Get-Process -Name 'RidgeRide*' -ErrorAction SilentlyContinue | Where-Object { !$_.Path -or $_.Path.StartsWith("$path/") })) {
        throw "Protected Mac package: $path"
    }
    & /usr/bin/codesign --verify --deep --strict "$path/RidgeRide.app"
    if ($LASTEXITCODE) { throw "Changed Mac package: $path" }
    Remove-Item -LiteralPath $path -Recurse -Force
}
