[CmdletBinding()]
param([Parameter(Mandatory)][string]$Package,[string]$Batch=(Get-Date -Format 'yyyyMMdd-HHmmss'))
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../..").Path
$install=(Resolve-Path -LiteralPath $Package).Path
if ($Batch -notmatch '^[a-zA-Z0-9_-]+$') {throw 'Invalid batch'}
$report="$root/Saved/Reports/Tests/Unified/$Batch"
New-Item -ItemType Directory -Path $report -ErrorAction Stop | Out-Null
$inputFile="$report/Replay.csv"
# ERideAction::Pedal and Jump. Preserve both edges and their order within the step.
@('step,action,value','1,6,1','30,14,1','60,14,0','300,6,0') | Set-Content -Encoding ascii $inputFile
$expected=$null
foreach ($fps in 0,30,60,144) {
    $log="$report/Replay-$fps.log"
    $options=@('--scene RideLab --mode free --quick_start 1 --enable_debug_hud 1', "--fps_limit $fps",
        "--replay `"$inputFile`"",'-RenderOffscreen','-unattended','-forcelogflush','-nosound','-windowed','-ResX=1280','-ResY=720',
        "-UserDir=`"$report/Profile-$fps`"","-abslog=`"$log`"",
        '-ExecCmds="Automation RunTests RidgeRide.Launch.CurrentScene;Quit"','-TestExit="Automation Test Queue Empty"')
    $p=Start-Process -FilePath "$install/RidgeRide.exe" -ArgumentList $options -WorkingDirectory $install -WindowStyle Hidden -PassThru
    if (!$p.WaitForExit(90000)) {throw "Timeout $log"}
    $raw=[IO.File]::ReadAllText($log)
    if ($p.ExitCode -ne 0 -or !$raw.Contains('RidgeReplay 4 events') -or !$raw.Contains('Result={Success} Name={CurrentScene}')) { throw "Failed: $log" }
    $events=@([regex]::Matches($raw,'RidgeEvent P1 #([0-9]+) [^\r\n]+') | Where-Object { [int]$_.Groups[1].Value -le 360 } | ForEach-Object Value)
    $timeline=$events -join '|'
    if ($timeline -notmatch '#60 .* input vz' -or $timeline -notmatch 'landing') {throw "Missing takeoff or landing: $timeline"}
    if ($null -eq $expected) { $expected=$timeline }
    if ($timeline -ne $expected) {throw "Mismatch: $fps fps $timeline"}
    "$fps $timeline" | Tee-Object -FilePath "$report/timeline.txt" -Append
}
