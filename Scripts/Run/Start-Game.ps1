# PowerShell 7. Supply game options verbatim, e.g. --scene Alpes --quick_start 2.
$ErrorActionPreference='Stop'
$install=$PSScriptRoot
$platform=if ($IsMacOS) { 'Mac' } else { 'Win64' }
$exe=if ($IsMacOS) { 'RidgeRide.app/Contents/MacOS/RidgeRide' } else { 'RidgeRide.exe' }
if (!(Test-Path -LiteralPath "$install/$exe" -PathType Leaf)) {
    $install=Get-Content -LiteralPath "$PSScriptRoot/../../Saved/Packages/$platform/Unified/current.txt" -First 1
}
$content=if ($IsMacOS) { "$install/RidgeRide.app/Contents/UE" } else { $install }
if (!(Test-Path -LiteralPath "$content/BuildInfo.json" -PathType Leaf)) { throw 'No complete unified package.' }
$launch=[Collections.Generic.List[string]]::new()
$save=$null
for ($i=0;$i -lt $args.Count;$i++) {
    $option=$args[$i]
    if ($option -in '--preset','--save_preset') {
        $i++
        $name=$args[$i]
        if ($name -notmatch '^[\p{L}\d_-]+$') { throw 'Specify a preset name without path separators.' }
        $file="$install/Profile/Presets/$name.json"
        if ($option -eq '--save_preset') { $save=$file; continue }
        foreach ($value in (Get-Content -Raw -LiteralPath $file | ConvertFrom-Json)) {
            $launch.Add($value)
        }
    } else { $launch.Add($option) }
}
if ($save) {
    $null=[IO.Directory]::CreateDirectory("$install/Profile/Presets")
    ConvertTo-Json -InputObject $launch | Set-Content -LiteralPath $save -Encoding utf8
}
$start=[Diagnostics.ProcessStartInfo]::new("$install/$exe")
$start.WorkingDirectory=$install
$start.ArgumentList.Add("-UserDir=$install/Profile")
foreach ($arg in $launch) { $start.ArgumentList.Add($arg) }
if ($launch.Contains('--help')) {
    $start.ArgumentList.Add('-nullrhi')
    $start.ArgumentList.Add('-unattended')
    $start.RedirectStandardOutput=$true
    $start.CreateNoWindow=$true
}
$process=[Diagnostics.Process]::Start($start)
if ($launch.Contains('--help')) {
    $stdout=$process.StandardOutput.ReadToEnd()
    $process.WaitForExit()
    if ($IsMacOS -and $process.ExitCode) { throw "RidgeRide exited with $($process.ExitCode)" }
    $helpLine=($stdout -split "\r?\n" | Select-String 'RidgeRide --scene' | Select-Object -First 1)
    if (!$helpLine) { $helpLine=Get-ChildItem "$install/Profile" -Recurse -Filter RidgeRide.log | Select-String 'RidgeRide --scene' | Select-Object -First 1 }
    if (!$helpLine) { throw 'No help text was emitted.' }
    Write-Output $helpLine.Line
} else {
    # Catch orderly startup rejection even when Windows GuardedMain returns 0.
    $log=Join-Path $install 'Profile/Saved/Logs/RidgeRide.log'
    if ($process.WaitForExit(4500)) {
        if (Test-Path -LiteralPath $log) {
            $problem=Select-String -LiteralPath $log -Pattern 'LogTemp: Error:|Fatal error:|RequestExitWithStatus\(0, [2-5][,)]' | Select-Object -First 1
            if ($problem) { throw $problem.Line }
        }
        if ($process.ExitCode) { throw "RidgeRide exited with $($process.ExitCode)" }
    } else { Write-Host "RidgeRide PID $($process.Id) in $install" }
}
