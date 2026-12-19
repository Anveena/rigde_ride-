# Actual packaged geometry, no steering or jump input. Keep two seconds of telemetry
# so later tree contacts can be distinguished from the initial bank crossing.
[CmdletBinding()]
param([Parameter(Mandatory)][string]$Package,[string]$Batch=(Get-Date -Format 'yyyyMMdd-HHmmss'))
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../..").Path
$install=(Resolve-Path -LiteralPath $Package).Path
if ($Batch -notmatch '^[a-zA-Z0-9_-]+$') { throw 'Invalid batch' }
$report=(New-Item "$root/Saved/Reports/Tests/CommonRide/$Batch" -ItemType Directory -ErrorAction Stop).FullName
$cases=@(
    @('Front','4204.10,-1963.24,-790',0,72),
    @('Graze','4204.52,-1961,-790',-72,72),
    @('Slow','4204.52,-1961,-790',-72,16),
    @('Guide','4204.20,-1961.12,-790',-91.55,72),
    @('Edge','4204.52,-1961,-790',-90,72)
)
$results=foreach ($case in $cases) {
    $id,$xyz,$yaw,$speed=$case
    $log="$report/$id.log"
    $profile="$report/$id"
    $launch="--scene Alpes --quick_start 1 --mode free --spawn_xyz $xyz --spawn_yaw $yaw --initial_speed $speed --record 1 --enable_debug_hud 1"
    $options=@($launch,'-nullrhi','-unattended','-forcelogflush','-nosound','-corelimit=5','-seconds=2',
        "-UserDir=`"$profile`"","-abslog=`"$log`"")
    $proc=Start-Process -FilePath "$install/RidgeRide.exe" -WorkingDirectory $install -ArgumentList $options -PassThru -WindowStyle Hidden
    if (!$proc.WaitForExit(60000)) { throw "Timeout in $id" }
    $raw=[IO.File]::ReadAllText($log)
    $events=@([regex]::Matches($raw,'RidgeEvent P1 #([0-9]+) [^\r\n]+') | ForEach-Object Value)
    $initial=($events | Where-Object { [int]($_.Split('#')[1].Split(' ')[0]) -le 120 }) -join '|'
    $trace=Get-ChildItem "$profile/Saved/Reports/Tests/Ride" -Filter '*-end.csv' -Recurse | Select-Object -First 1
    $frames=Import-Csv $trace.FullName
    $ok=$proc.ExitCode -eq 0 -and $raw.Contains('RideContact ') -and $frames.Count -ge 220 -and
        [math]::Abs([double]$frames[0].speed_kmh-$speed) -lt 2
    $crossing=switch ($id) {
        'Front' { $initial -match 'crest vz [^|]+ > [1-9]' -and $initial -notmatch 'fall /|shoulder normal' -and
            @($frames | Where-Object { $_.grounded -eq '0' }).Count -gt 30 }
        'Slow' { ($events -join '|') -notmatch 'fall /|shoulder normal' -and [double]$frames[-1].x_m -gt 4205.5 }
        'Guide' { $initial -notmatch 'fall /|shoulder normal' -and [double]$frames[119].y_m -lt -1976 }
        default { $initial -match 'shoulder normal' -and $initial -match 'fall / obstacle' }
    }
    [pscustomobject]@{Id=$id;Pass=($ok -and $crossing);Launch=$launch;Events=($events -join '|')}
}
$results | Export-Csv "$report/results.csv" -NoTypeInformation
$results | Format-Table Id,Pass
if ($results.Pass -contains $false) { throw "Shoulder regression $report" }
