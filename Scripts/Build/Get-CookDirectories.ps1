param([Parameter(Mandatory)]$Source)
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../..").Path
$vehicles="$root/Content/RidgeRide/Vehicles"
$libraries=@("$root/Content/RidgeRide/Environment") + @($source.scenes | Where-Object library | ForEach-Object { "$root/Content/"+$_.library.Substring(6) })
$terrainFolders=foreach ($entry in $source.scenes | Where-Object environment) {
    $plan=Get-Content -Raw -LiteralPath "$root/$($entry.environment)" | ConvertFrom-Json
    foreach ($asset in @($plan.terrainMaterial)+@($plan.materialOverrides.psobject.Properties.Value)) {
        if ($asset) { Split-Path -Parent ("$root/Content/"+$asset.Substring(6)) }
    }
}
return (@("$vehicles/Bikes","$vehicles/Snowboards","$vehicles/Skis") + @(@($libraries)+@($terrainFolders) | Sort-Object -Unique)) -join '+'
