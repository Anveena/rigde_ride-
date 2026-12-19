[CmdletBinding()]
param([Parameter(Mandatory)][string]$Directory,[string]$Python=$env:PYTHON_EXE)
$ErrorActionPreference='Stop'
if (!$Python) { $Python="$env:UE_59_ROOT/Engine/Binaries/ThirdParty/Python3/3.13/Win64/python.exe" }
$catalog=& $Python -I -B "$PSScriptRoot/world_messages.py" $Directory --verify
if ($LASTEXITCODE) { throw "Invalid Scenes.pb or payload in $Directory" }
$catalog | ConvertFrom-Json
