[CmdletBinding()]
param([Parameter(Mandatory)][string]$Package,
      [string]$EngineRoot=$env:UE_59_ROOT,
      [switch]$ObjectBlocks,
      [string]$Batch=(Get-Date -Format 'yyyyMMdd-HHmmss'))
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../..").Path
if ($Batch -notmatch '^[A-Za-z0-9_-]+$') { throw 'Invalid batch' }
$phase=if ($ObjectBlocks) { 'P2' } else { 'P1' }
$report=(New-Item -ItemType Directory -Path "$root/Saved/Reports/Tests/WorldData/$phase/$Batch").FullName
$engine=(Resolve-Path -LiteralPath "$EngineRoot/Engine").Path
$python=if ($env:PYTHON_EXE) { $env:PYTHON_EXE } else { "$engine/Binaries/ThirdParty/Python3/3.13/Win64/python.exe" }
& $python -I -B "$root/Scripts/Protocol/generate.py" $engine --check | Tee-Object "$report/generation.txt"
if ($LASTEXITCODE) { throw 'Stale protocol bindings' }
& $python -I -B "$PSScriptRoot/test_protocol_generation.py" $engine > "$report/generation-tests.txt"
if ($LASTEXITCODE) { throw 'Protocol generator regression failed' }
$install=(Resolve-Path -LiteralPath $Package).Path
$info=Get-Content "$install/BuildInfo.json" -Raw | ConvertFrom-Json
if (!$info.Files.'RidgeRide/Binaries/Win64/RidgeRide.exe' -or !$info.Files.'NOTICES.txt') {
    throw 'Missing Development binary or license hash'
}
foreach ($entry in $info.Files.psobject.Properties) {
    if ((Get-FileHash -LiteralPath "$install/$($entry.Name)").Hash -ne $entry.Value) { throw "Package mismatch: $($entry.Name)" }
}
Copy-Item -LiteralPath "$install/BuildInfo.json" -Destination $report
$test='RidgeRide.Protocol.TreeProbe'
$expected=1
if ($ObjectBlocks) {
    $test+='+RidgeRide.Protocol.ObjectBlocks'
    $expected=2
}
foreach ($target in 'Editor','Win64') {
    $profile="$report/$target"
    $log="$report/$target.log"
    & $python -I -B "$PSScriptRoot/test_protocol.py" write $profile | Tee-Object "$report/$target-input.txt"
    if ($LASTEXITCODE) { throw "Python writer failed for $target" }
    $argsUE=@('--scene CollisionLab --quick_start 1','-nullrhi','-unattended','-nosound','-NoSplash',
        '-NoP4','-NoLiveCoding','-forcelogflush',"-UserDir=`"$profile`"","-abslog=`"$log`"",
        "-ExecCmds=`"Automation RunTests $test;Quit`"",'-TestExit="Automation Test Queue Empty"')
    if ($target -eq 'Editor') {
        $exe="$engine/Binaries/Win64/UnrealEditor-Cmd.exe"
        $argsUE=@("`"$root/RidgeRide.uproject`"",'-game')+$argsUE
        $cwd=$root
    } else {
        $exe="$install/RidgeRide.exe"
        $cwd=$install
    }
    $process=Start-Process -FilePath $exe -WorkingDirectory $cwd -ArgumentList $argsUE -WindowStyle Hidden -PassThru
    if (!$process.WaitForExit(180000)) { throw "Timeout $target ($($process.Id))" }
    $text=[IO.File]::ReadAllText($log)
    $run=& "$PSScriptRoot/Read-AutomationResult.ps1" -LogText $text -Tests $test
    if ($process.ExitCode -or !$run.Complete -or $run.Successes -ne $expected -or
        $text -match 'Fatal error:|Ensure condition failed|LogTemp: Error:' -or
        [regex]::Matches($text,'LogAutomationController: Probe [^ ]+ bytes=\d+ result=\d+').Count -ne 10) {
        throw "UE protocol test failed. Inspect $log"
    }
    & $python -I -B "$PSScriptRoot/test_protocol.py" verify $profile | Tee-Object "$report/$target-output.txt"
    if ($LASTEXITCODE) { throw "Python verification failed for $target" }
    Write-Host "PASS $target with $($info.Version) in $report"
}
