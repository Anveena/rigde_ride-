[CmdletBinding()]
param(
    [string]$Goal,
    [string[]]$Target,
    [switch]$StrictLocal
)
$ErrorActionPreference = 'Stop'
$python = $env:PYTHON_EXE
if (!$python -and $env:UE_59_ROOT) {
    $python = & "$PSScriptRoot/../Build/Get-EnginePython.ps1"
}
if (!$python) {
    $python = (Get-Command python3.15.exe, python3.13.exe, python.exe -ErrorAction SilentlyContinue |
        Where-Object Source -NotLike '*\Microsoft\WindowsApps\*' | Select-Object -First 1).Source
}
if (!$python) { throw 'Set PYTHON_EXE or UE_59_ROOT to use the documentation checks.' }
$arguments = @('-I', '-B', '-X', 'utf8', "$PSScriptRoot/test_project_rules.py")
if ($Goal) { $arguments += @('--goal', $Goal.ToUpperInvariant()) }
foreach ($path in $Target) { $arguments += @('--target', $path) }
if ($StrictLocal) { $arguments += '--strict-local' }
& $python @arguments
if ($LASTEXITCODE -ne 0) { throw 'Project documentation check failed.' }
