# One-time, opt-in local installation. The normal build runs entirely offline.
[CmdletBinding()]
param([string]$EngineRoot=$env:UE_59_ROOT)
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../..").Path
& "$root/Scripts/Coordination/Get-CodeLock.ps1" -Heartbeat | Out-Null
$python=& "$root/Scripts/Build/Get-EnginePython.ps1" -EngineRoot $EngineRoot
if (!(Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Set UE_59_ROOT or PYTHON_EXE first.' }
$tools=if ($env:RIDGE_PROTOCOL_TOOLS) { $env:RIDGE_PROTOCOL_TOOLS } else { "$root/Saved/Work/Tools/Protocol/30.0" }
if (Test-Path -LiteralPath $tools) { throw "Choose a fresh RIDGE_PROTOCOL_TOOLS directory. Already exists: $tools" }
$tools=(New-Item -ItemType Directory -Path $tools).FullName
function Save-ProtocolFile([string]$Url,[string]$Name,[string]$Hash) {
    $path=Join-Path $tools $Name
    $null=[IO.Directory]::CreateDirectory((Split-Path -Parent $path))
    Invoke-WebRequest -Uri $Url -OutFile $path -TimeoutSec 90
    if ((Get-FileHash -LiteralPath $path).Hash -ne $Hash) { throw "SHA-256 mismatch: $Name" }
}
$release='https://github.com/protocolbuffers/protobuf/releases/download/v30.0'
if ($IsMacOS) {
    Save-ProtocolFile "$release/protoc-30.0-osx-universal_binary.zip" 'protoc.zip' '31418A84F0FAA1F636FF99A59611525F716F584537F673F1FA6FBAA23E9BE0F8'
    $wheel='protobuf-6.30.0-cp39-abi3-macosx_10_9_universal2.whl'
    Save-ProtocolFile "https://files.pythonhosted.org/packages/a1/7d/a7dfa7aa3deda114920b1ed57c0026e85a976e74658db2784a0443510252/$wheel" $wheel '52D4BB6FE76005860E1D0B8BFA126F5C97C19CC82704961F60718F50BE16942D'
} else {
    Save-ProtocolFile "$release/protoc-30.0-win64.zip" 'protoc.zip' 'C84C30DAC88C68B40A2E47C5B6C762DC1EC09AEEB32C1D1E7ECF25D79DCF9CDA'
    $wheel='protobuf-6.30.0-cp310-abi3-win_amd64.whl'
    Save-ProtocolFile "https://files.pythonhosted.org/packages/57/50/2ea2fb4533321438f5106723c70c303529ba184540e619ebe75e790d402e/$wheel" $wheel '9B33D51CC95A7EC4F407004C8B744330B6911A37A782E2629C67E1E8AC41318F'
}
Expand-Archive -LiteralPath "$tools/protoc.zip" -DestinationPath "$tools/protoc"
if ($IsMacOS) {
    & /bin/chmod +x "$tools/protoc/bin/protoc"
    if ($LASTEXITCODE) { throw 'Cannot set protoc executable permission' }
}
& $python -I -m pip install --no-index --no-deps --disable-pip-version-check --no-compile --target "$tools/python" "$tools/$wheel"
if ($LASTEXITCODE) { throw 'Local Python protobuf install failed' }
$pb='https://raw.githubusercontent.com/protocolbuffers/protobuf/v30.0/src/google/protobuf'
$absl='https://raw.githubusercontent.com/abseil/abseil-cpp/20240722.0/absl/numeric'
Save-ProtocolFile "$pb/port_def.inc" 'include/google/protobuf/port_def.inc' '948C73D163B93FA6F5335F2B17F2701A47121F09FBE571FB65616C14EA49C22C'
Save-ProtocolFile "$pb/port_undef.inc" 'include/google/protobuf/port_undef.inc' 'BDAABFE52A163BA68E67C01BE2F9F5BBED5DAE5F1D843D5EF3E9EF15302C1A6A'
Save-ProtocolFile "$absl/int128_have_intrinsic.inc" 'include/absl/numeric/int128_have_intrinsic.inc' 'BFB589F4998C1660081F16B5D5E24A93A3BB98091FC12F4AEE229EB3C94DB480'
Save-ProtocolFile "$absl/int128_no_intrinsic.inc" 'include/absl/numeric/int128_no_intrinsic.inc' '0EA92E2E2CBBD436719F58A58743A15C8FF3C9F9DF45428410C65883296CA4D2'
Write-Host "Installed local tools in $tools"
