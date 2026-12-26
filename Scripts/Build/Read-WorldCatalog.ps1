[CmdletBinding()]
param([Parameter(Mandatory)][string]$Directory,[string]$Python=$env:PYTHON_EXE)
$ErrorActionPreference='Stop'
if (!$Python) { $Python=& "$PSScriptRoot/Get-EnginePython.ps1" }
$catalog=& $Python -I -B "$PSScriptRoot/world_messages.py" $Directory --verify
if ($LASTEXITCODE) { throw "Invalid Scenes.pb or payload in $Directory" }
$catalog | ConvertFrom-Json
