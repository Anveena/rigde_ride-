# Requires PowerShell 7.5. Headless logic matrix complements the rendered Test-Unified suite.
[CmdletBinding()]
param([Parameter(Mandatory)][string]$Package,[string]$Batch=(Get-Date -Format 'yyyyMMdd-HHmmss'))
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../..").Path
$install=(Resolve-Path -LiteralPath $Package).Path
if ($Batch -notmatch '^[a-zA-Z0-9_-]+$') { throw 'Invalid batch' }
$report=(New-Item "$root/Saved/Reports/Tests/CommonRide/$Batch" -ItemType Directory -ErrorAction Stop).FullName
$binary='RidgeRide/Binaries/Win64/RidgeRide.exe'
$info=Get-Content "$install/BuildInfo.json" -Raw | ConvertFrom-Json
$sha=(Get-FileHash "$install/$binary").Hash
if ($sha -ne $info.Files.$binary) { throw 'Unexpected game binary' }
$catalog=& "$root/Scripts/Build/Read-WorldCatalog.ps1" -Directory "$install/RidgeRide/Maps"
$cases=foreach ($map in $catalog.scenes.id) {
    foreach ($mode in 'free','physics_lab','trick_practice','speed_test','contact_practice') {
        [pscustomobject]@{Id="$map-$mode";Mode=$mode;Args="--scene $map --mode $mode --quick_start 2 --start_gate 1";
            Tests='RidgeRide.Launch.CurrentScene+RidgeRide.Shared.Physics'}
    }
}
$cases+=[pscustomobject]@{Id='Routes';Mode='free';Args='--scene Alpes';Tests='Alpes.Pace+Alpes.Forks'}
$cases+=[pscustomobject]@{Id='Timber';Mode='free';Args='--scene Alpes --spawn Forest';Tests='Alpes.Timber'}
$cases+=[pscustomobject]@{Id='Fast';Mode='free';Args='--scene Alpes -FastDescent -ClearClutter';Tests='Alpes.Traverse'}
$cases+=[pscustomobject]@{Id='NoJump';Mode='free';Args='--scene Alpes -FastDescent';Tests='Alpes.Traverse'}
$results=$cases | ForEach-Object -ThrottleLimit 2 -Parallel {
    $ErrorActionPreference='Stop'
    $case=$_
    $dir=$using:report
    $pkg=$using:install
    $log="$dir/$($case.Id).log"
    $options=@($case.Args,'-nullrhi','-forcelogflush','-unattended','-nosound','-NoSplash','-NoP4','-NoLiveCoding','-corelimit=5',
        "-UserDir=`"$dir/$($case.Id)`"","-abslog=`"$log`"",
        "-ExecCmds=`"Automation RunTests $($case.Tests);Quit`"","-TestExit=`"Automation Test Queue Empty`"")
    $proc=Start-Process -FilePath "$pkg/RidgeRide.exe" -WorkingDirectory $pkg -ArgumentList $options -WindowStyle Hidden -PassThru
    if (!$proc.WaitForExit(120000)) { throw "Timed out $log ($($proc.Id))" }
    $raw=[IO.File]::ReadAllText($log)
    $ok=$proc.ExitCode -eq 0 -and $raw.Contains("RideMode $($case.Mode) ") -and
        $raw -notmatch 'Result=\{Fail|Fatal error:|Ensure condition failed|LogTemp: Error:'
    foreach ($test in $case.Tests.Split('+')) {
        $ok=$ok -and $raw.Contains("Path={$test}") -and ($raw -match ("Result=\{Success\}.*Path=\{"+[regex]::Escape($test)+"\}"))
    }
    $sample=[regex]::Match($raw,'CommonRide v120=[^\r\n]+').Value
    if ($case.Id -eq 'Routes') { $ok=$ok -and $raw.Contains('Fork 2 jump release') -and $raw.Contains('trail steps') }
    elseif ($case.Id -in 'Fast','NoJump') { $ok=$ok -and $raw.Contains('Reached valley') -and $raw.Contains('nearCap') }
    elseif ($case.Id -eq 'Timber') { $ok=$ok -and $raw.Contains('Timber run 4') }
    else {
        $ok=$ok -and $raw.Contains('seat=2 pos_cm=') -and $sample -and $raw.Contains('CommonBank right=1 left=1')
    }
    [pscustomobject]@{Id=$case.Id;Pass=$ok;Sample=$sample;Args=$case.Args;Tests=$case.Tests;SHA256=$using:sha}
} | Sort-Object Id
$results | Export-Csv "$report/results.csv" -NoTypeInformation
$results | Format-Table Id,Pass
$samples=@($results.Sample | Where-Object { $_ } | Select-Object -Unique)
if ($results.Count -ne $cases.Count -or $results.Pass -contains $false -or $samples.Count -ne 1) {
    throw "Mode or cross-scene parity failure. See $report/results.csv"
}
Write-Host "$($results.Count) groups passed. $samples"
