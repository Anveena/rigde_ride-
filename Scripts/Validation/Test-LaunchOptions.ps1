[CmdletBinding()]
param([Parameter(Mandatory)][string]$Package,[string]$Batch=(Get-Date -Format 'yyyyMMdd-HHmmss'))
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../..").Path
$install=(Resolve-Path -LiteralPath $Package).Path
$content=$install
$exe="$install/RidgeRide.exe"
$processOptions=@{WindowStyle='Hidden'}
if ($IsMacOS) {
    $content="$install/RidgeRide.app/Contents/UE"
    $exe="$install/RidgeRide.app/Contents/MacOS/RidgeRide"
    $processOptions=@{}
}
if ($Batch -notmatch '^[a-zA-Z0-9_-]+$') {throw 'Invalid batch'}
$report="$root/Saved/Reports/Tests/Unified/$Batch"
New-Item -ItemType Directory -Path $report -ErrorAction Stop | Out-Null
$cases=@(
    @('Help','--help',0,'RidgeRide --scene'),
    @('Unknown','--scene MissingScene',2,'Unknown scene'),
    @('Invalid','--scene Alpes --spawn Other',2,'Invalid spawn'),
    @('Override','-RidgeMountain=Other.bin',2,'Use --scene'),
    @('Study','-RidgeMeshRide=Other.mesh',2,'requires an isolated editor'),
    @('Alias','--scence RideLab --mode free --start_right_way 1 --spawn_xyz 10,-1,0 --spawn_yaw -5 --initial_speed 20 -ExecCmds="quit"',0,
        'RidgeReady scene=RideLab seat=1 pos_cm=X=1000.000 Y=-100.000 Z=0.000 speed_kmh=20.00 yaw=-5.00')
)
foreach ($case in $cases) {
    $name,$argsText,$code,$marker=$case
    $log="$report/$name.log"
    $options=@($argsText,'-nullrhi','-forcelogflush','-unattended','-nosound',"-UserDir=`"$report/User`"","-abslog=`"$log`"")
    $p=Start-Process -FilePath $exe -ArgumentList $options -WorkingDirectory $install @processOptions -PassThru
    if (!$p.WaitForExit(60000)) {throw "Timeout $log"}
    $raw=[IO.File]::ReadAllText($log)
    # UE Windows GuardedMain returns the init result after an orderly shutdown.
    # Check the requested status AND explicit rejection before the first rider is created.
    $statusOk=if ($code) {
        $status=if ($IsMacOS) { "RequestExitWithStatus(0, $code)" } else { "RequestExitWithStatus(0, $code," }
        $p.ExitCode -in @(0,$code) -and $raw.Contains($status) -and $raw.Contains('LogTemp: Error: RidgeLaunch:')
    } else { $p.ExitCode -eq 0 -and !$raw.Contains('LogTemp: Error:') }
    if (!$statusOk -or !$raw.Contains($marker) -or $raw -match 'Ensure condition failed|Fatal error:' -or
        ($code -and $raw.Contains('RidgeReady scene='))) {
        throw "Unexpected $name result, exit $($p.ExitCode). See $log"
    }
    if ($name -eq 'Help') {
        $catalog=& "$root/Scripts/Build/Read-WorldCatalog.ps1" -Directory "$content/RidgeRide/Maps"
        if (!$raw.Contains("Maps/Scenes.pb default=$($catalog.default)")) { throw "Missing default $log" }
        foreach ($entry in $catalog.scenes) {
            $points=@('Start')
            if ($entry.world.spawns) { $points+=$entry.world.spawns.PSObject.Properties.Name }
            if (!$raw.Contains("Scene $($entry.id) variant=$($entry.variant) spawn=$($points -join '|')")) {
                throw "Missing scene or spawn $log"
            }
        }
    }
    Write-Host "$name requested=$code host=$($p.ExitCode)"
}
