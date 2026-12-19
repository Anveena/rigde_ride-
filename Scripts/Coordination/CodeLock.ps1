# PowerShell 7. Serialize metadata updates, including check-and-delete, across sessions.
$ErrorActionPreference = 'Stop'
$LockRoot = (Resolve-Path "$PSScriptRoot/../..").Path
$LockFile = Join-Path $LockRoot 'code.lock'
function Get-LockDigest([string]$Text) {
    [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes($Text)))
}
function Invoke-LockOperation([scriptblock]$Action) {
    $mutex = [Threading.Mutex]::new($false, "Global\RidgeRide-$(Get-LockDigest $LockRoot.ToUpperInvariant())")
    try {
        try { $null = $mutex.WaitOne() } catch [Threading.AbandonedMutexException] {}
        try { & $Action } finally { $mutex.ReleaseMutex() }
    } finally { $mutex.Dispose() }
}
function Read-CodeOwner {
    if ([IO.File]::Exists($LockFile)) { [IO.File]::ReadAllText($LockFile) | ConvertFrom-Json -DateKind String }
}
function Assert-CodeOwner {
    $entry = Read-CodeOwner
    if (!$entry -or !$env:RIDGE_LOCK_TOKEN -or $entry.TokenHash -cne (Get-LockDigest $env:RIDGE_LOCK_TOKEN)) {
        throw 'Acquire code.lock in this session before writing shared files.'
    }
    $entry
}
function Write-CodeMetadata($Entry, [string]$File) {
    $tmp = "$File.$([guid]::NewGuid()).tmp"
    [IO.File]::WriteAllText($tmp, ($Entry | ConvertTo-Json))
    [IO.File]::Move($tmp, $File, $true)
}
