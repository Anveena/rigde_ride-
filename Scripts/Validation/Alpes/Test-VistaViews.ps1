# Verify the live package, using a separate save directory for each camera run.
[CmdletBinding()]
param([Parameter(Mandatory)][string]$Package,[string]$Batch=(Get-Date -Format 'yyyyMMdd-HHmmss'),
      [string[]]$Maps,[switch]$Low)
$ErrorActionPreference='Stop'
$Root=(Resolve-Path "$PSScriptRoot/../../..").Path
$Archive=(Resolve-Path -LiteralPath $Package).Path
if ($Batch -notmatch '^[a-zA-Z0-9_-]+$') {throw 'Invalid batch'}
$Scene=(& "$Root/Scripts/Build/Read-WorldCatalog.ps1" -Directory "$Archive/RidgeRide/Maps").scenes |
    Where-Object id -eq 'Alpes'
if (!$Scene) {throw 'Missing Alpes'}
$Preset=if ($Low) {'Low'} else {'Default'}
$Report=(New-Item -ItemType Directory -Path "$Root/Saved/Reports/Tests/Alpes/$Batch/$Preset").FullName
$Frames = @{
    Village = @('Village','VillageRide','VillageBend')
    Forest  = @('Timber','Trees','Windthrow')
    Meadow  = @('Meadow','MeadowRide','MeadowBend')
    Wild    = @('Wild','Thicket','Deadfall')
    Scree   = @('Scree','ScreeRide','ScreeBend')
    Glacier = @('Glacier','Ridge','Serac')
}
$Commands=@()
if ($Low) {
    foreach ($Group in 'ViewDistance','AntiAliasing','Shadow','GlobalIllumination','Reflection',
                       'PostProcess','Texture','Effects','Foliage','Shading','Landscape') {
        $Commands += "sg.${Group}Quality 0"
    }
}
if (!$Maps) { $Maps=$Scene.world.spawns.psobject.Properties.Name }
$Expected='A01 A02 B01 C01 C02 D01 D02 G01 G02 G03 G04 G06 H01 H02 H03 H04 H06 J01 J02 J03 J04 J05 J06 J07 J08 J09 J10 J11 K01 K02 K03 K04 K07 K08 K09'.Split(' ')
function Test-VistaLog([string]$Path) {
    $Text=Get-Content -LiteralPath $Path -Raw
    if (!$Text.Contains("LogLoad: LoadMap: $($Scene.level)?") -or
        !$Text.Contains('Creating D3D12 RHI with Max Feature Level SM6') -or
        !$Text.Contains('PCD3D_SM6') -or !$Text.Contains('r.Nanite.ProjectEnabled:1')) {
        throw "Level, DX12/SM6 or Nanite not confirmed in $Path"
    }
    $Seen=[regex]::Matches($Text,'Field group ([A-Z][0-9]{2}):') | ForEach-Object {$_.Groups[1].Value} | Sort-Object -Unique
    if (Compare-Object $Expected $Seen) {throw "Environment group mismatch in $Path"}
    $Run=& "$PSScriptRoot/../Read-AutomationResult.ps1" -LogText $Text -Tests 'Alpes.OpenMountain'
    if (!$Run.Complete) {throw "Incomplete split screen test in $Path"}
    # Windows reports optional profiler DLLs even on healthy development builds.
    $Problems = @(
        ': (?:Fatal )?Error:', 'Result=\{Fail', 'Missing usage flag', 'Failed to compile Material',
        'Missing [^\r\n]*material', 'Invalid field geometry', 'Default Material will be used',
        'Failed to (?:load|find)(?! [^\r\n]*\.dll\b)', "Couldn't find file for package",
        'Missing package', 'Unable to load package'
    )
    if ($Text -match ($Problems -join '|')) { throw "Found '$($Matches[0])' in $Path" }
}

foreach ($Map in $Maps) {
    if (!$Frames.ContainsKey($Map) -or !$Scene.world.spawns.$Map) {throw "Unknown view $Map"}
    $Log="$Report/$Map.log"
    $Profile="$Report/$Map"
    $Run=($Commands + 'Automation RunTests Alpes.OpenMountain;Quit') -join ','
    $Arguments=@("--scene Alpes --spawn $Map",'-InspectTerrain','-RenderOffscreen','-nosound',
        '-unattended','-forcelogflush','-windowed','-ResX=1600','-ResY=900',
        '-DisablePlugins=XInputDevice,GameInputWindows',"-UserDir=`"$Profile`"","-abslog=`"$Log`"",
        "-ExecCmds=`"$Run`"",'-TestExit="Automation Test Queue Empty"')
    $Process=Start-Process -FilePath "$Archive/RidgeRide.exe" -ArgumentList $Arguments -WorkingDirectory $Archive -WindowStyle Hidden -PassThru
    if (!$Process.WaitForExit(150000) -or $Process.ExitCode) {throw "View failed for $Map. See $Log"}
    Test-VistaLog $Log
    foreach ($Name in $Frames[$Map]) {
        $File=Get-Item -LiteralPath "$Profile/Saved/$Name.png"
        $Image=[System.Drawing.Image]::FromFile($File.FullName)
        try {
            if ($Image.Width -ne 1600 -or $Image.Height -ne 900) {throw "Unexpected image dimensions $File"}
        } finally { $Image.Dispose() }
    }
    Write-Host "$Preset $Map passed. Three frames in $Profile/Saved"
}
