param([string]$EngineRoot=$env:UE_59_ROOT)
$ErrorActionPreference='Stop'
if ($env:PYTHON_EXE) { return $env:PYTHON_EXE }
$base="$EngineRoot/Engine/Binaries/ThirdParty/Python3/3.13"
if ($IsMacOS) {
    foreach ($name in 'python3','python3.13') {
        if (Test-Path -LiteralPath "$base/Mac/bin/$name" -PathType Leaf) { return "$base/Mac/bin/$name" }
    }
    throw 'Set UE_59_ROOT or PYTHON_EXE to a Python 3.13 installation.'
}
return "$base/Win64/python.exe"
