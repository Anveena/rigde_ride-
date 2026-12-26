[CmdletBinding()]
param([Parameter(Mandatory)][string]$Package,
      [ValidateSet('Smoke','Full','Delivery')][string]$Suite='Smoke',
      [string]$Batch=(Get-Date -Format 'yyyyMMdd-HHmmss'))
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
    & /usr/bin/codesign --verify --deep --strict "$install/RidgeRide.app"
    if ($LASTEXITCODE) { throw 'Invalid Mac app signature' }
}
$info=Get-Content -Raw -LiteralPath "$content/BuildInfo.json" | ConvertFrom-Json
$binaryHash=if ($IsMacOS) { (Get-FileHash -LiteralPath $exe).Hash } else { $info.Files.'RidgeRide/Binaries/Win64/RidgeRide.exe' }
if ($Batch -notmatch '^[a-zA-Z0-9_-]+$') { throw 'Invalid batch' }
$report="$root/Saved/Reports/Tests/Unified/$Batch"
New-Item -ItemType Directory -Path $report -ErrorAction Stop | Out-Null
foreach ($pair in $info.Files.psobject.Properties) {
    if ((Get-FileHash -LiteralPath "$content/$($pair.Name)").Hash -ne $pair.Value) { throw "Hash mismatch: $($pair.Name)" }
}
$results=[Collections.Generic.List[object]]::new()
function Invoke-RideTest([string]$Id,[string]$Options,[string]$Tests='RidgeRide.Launch.CurrentScene') {
    if ($Id -in 'FreeLab','Park','Alpes','Lab','Glacier','Objects') { $Tests+='+RidgeRide.Shared.Physics' }
    if ($Id -eq 'Alpes') { $Tests+='+RidgeRide.Shared.VisibleShoulders' }
    $log="$report/$Id.log"
    $profile=if ($Suite -eq 'Delivery') { "$install/Profile/Verification" } else { "$install/Profile" }
    if ($IsMacOS) { $profile="$report/Profile" }
    $launch=@($Options,'-RenderOffscreen','-forcelogflush','-unattended','-nosound','-NoSplash','-NoP4','-NoLiveCoding',
        '-windowed','-ResX=1280','-ResY=720',"-UserDir=`"$profile`"","-abslog=`"$log`"",
        "-ExecCmds=`"Automation RunTests $Tests;Quit`"","-TestExit=`"Automation Test Queue Empty`"")
    $process=Start-Process -FilePath $exe -WorkingDirectory $install -ArgumentList $launch @processOptions -PassThru
    if (!$process.WaitForExit(180000)) { throw "Timed out $Id ($($process.Id))" }
    $raw=[IO.File]::ReadAllText($log)
    $run = & "$PSScriptRoot/Read-AutomationResult.ps1" -LogText $raw -Tests $Tests
    $passed = $run.Successes
    if (!$run.Complete) {
        Write-Warning "$Id completed $passed of $($run.Expected) discovered tests. Missing $($run.Missing). See $log"
    }
    $sm6=$raw.Contains('Creating D3D12 RHI with Max Feature Level SM6') -and $raw.Contains('PCD3D_SM6')
    $rendererOk=if ($IsMacOS) {
        $raw -match 'LogMetal: (Display: +Device ID:|Warning: GPU descriptor .*IORegistry failed to match Metal)'
    } else { $sm6 }
    $ok=$process.ExitCode -eq 0 -and $run.Complete -and $rendererOk -and
        $raw -notmatch 'Result=\{Fail|Fatal error:|LogTemp: Error:|Failed to compile Material|missing usage flag Nanite|Failed to find package'
    if ($Options -match '--quick_start [12]') { $ok=$ok -and $raw.Contains('RidgeReady scene=') -and $raw.Contains('RidgeTrace ') }
    $row=[ordered]@{Id=$Id;Pass=$ok;Successes=$passed;Expected=$run.Expected;Missing=$run.Missing;Exit=$process.ExitCode;DX12_SM6=$sm6;Options=$Options;Tests=$Tests;
        Version=$info.Version;SHA256=$binaryHash}
    if ($IsMacOS) { $row.Metal=$rendererOk }
    $results.Add([pscustomobject]$row)
    $results | Export-Csv "$report/results.csv" -NoTypeInformation
    Write-Host "$Id pass=$ok tests=$passed rendererOK=$rendererOk"
}
Invoke-RideTest 'Menu' '' 'RidgeRide.Launch.Options+RidgeRide.Launch.CurrentScene'
Invoke-RideTest 'FreeLab' '--scene RideLab --mode free --quick_start 1 --enable_debug_hud 1 --record 1 --initial_speed 35'
Invoke-RideTest 'Lab' '--scene RideLab --quick_start 2 --enable_debug_hud 1 --debug_page contact'
Invoke-RideTest 'Objects' '--scene CollisionLab --spawn Grass --quick_start 1 --enable_debug_hud 1 --debug_page contact' 'RidgeRide.Launch.CurrentScene+RidgeRide.Objects'
Invoke-RideTest 'Park' '--scene StylePark --quick_start 2 --p1_rider Rider11 --p2_vehicle Snowboard01 --enable_debug_hud 1 --debug_page events'
Invoke-RideTest 'Alpes' '--scene Alpes --spawn Forest --quick_start 2 --enable_debug_hud 1'
Invoke-RideTest 'Glacier' '--scene Alpes --spawn Glacier --quick_start 1 --enable_hud 0 --enable_debug_hud 1'
if ($Suite -eq 'Full') {
    Invoke-RideTest 'PortableLab' '--scene Alpes --mode physics_lab --quick_start 1 --start_gate 1'
    Invoke-RideTest 'PortableReview' '--scene Alpes --mode trick_practice --quick_start 2'
    Invoke-RideTest 'PortableTiming' '--scene StylePark --mode speed_test --quick_start 1'
    Invoke-RideTest 'PortableContact' '--scene Alpes --spawn Forest --mode contact_practice --quick_start 1'
    Invoke-RideTest 'FreeLanes' '--scene RideLab --mode free --quick_start 2'
    Invoke-RideTest 'Bike' '--scene RideLab --mode free' 'RidgeRide.Bike+RidgeRide.Camera'
    Invoke-RideTest 'Split' '--scene RideLab --mode free' 'RidgeRide.Local.SplitScreen'
    Invoke-RideTest 'Solo' '--scene RideLab --mode free' 'RidgeSolo.Menu.Single'
    Invoke-RideTest 'Gear' '--scene RideLab --mode free' 'RidgeBikes.Selection.Catalog+RidgeSnow.Selection.Catalog'
    # Each probe claims virtual devices. A new process keeps the next seat assignment independent.
    foreach ($probe in 'Inputs','Reconnect','RewindDisconnect','StationInputs') {
        Invoke-RideTest "Seat$probe" '--scene RideLab' "RidgeSeat$probe.Lab"
    }
    Invoke-RideTest 'Training' '--scene RideLab' 'RidgeLab.Course+RidgeLab.Surface+RidgeLab.Field+RidgeLab.Handling+RidgeLab.Contact'
    Invoke-RideTest 'Tricks' '--scene StylePark' 'RidgePark.Course+RidgePark.Client'
    Invoke-RideTest 'Mountain' '--scene Alpes' 'Alpes.OpenMountain+Alpes.Traverse'
}
$samples=foreach ($id in 'FreeLab','Lab','Park','Alpes','Glacier','Objects') {
    $found=Select-String -Path "$report/$id.log" -Pattern 'CommonRide v120=.*' | Select-Object -First 1
    if (!$found) { throw "No shared ride sample for $id" }
    $found.Matches[0].Value.Trim()
}
$samples | Set-Content "$report/Parity.txt"
if (($samples | Select-Object -Unique).Count -ne 1) { throw "Handling differs between scenes: $report/Parity.txt" }
if ($results.Pass -contains $false) { throw "See $report/results.csv" }
Write-Host "Verified $($info.Version) at $report"
