[CmdletBinding()]
param([Parameter(Mandatory)][string]$Task,[Parameter(Mandatory)][string]$Scope,
      [string]$Session = [guid]::NewGuid().ToString('N'), [switch]$NoWait)
. "$PSScriptRoot/CodeLock.ps1"
if (!$env:RIDGE_LOCK_TOKEN) { $env:RIDGE_LOCK_TOKEN = [guid]::NewGuid().ToString('N') }
do {
    $acquired = Invoke-LockOperation {
        $old = Read-CodeOwner
        if ($old) {
            if ($old.TokenHash -ceq (Get-LockDigest $env:RIDGE_LOCK_TOKEN)) { throw 'Already holding code.lock' }
            Write-Host "Busy: $($old.Session) / $($old.Task), heartbeat $($old.Heartbeat)"
            return $false
        }
        $now = [datetime]::UtcNow.ToString('o')
        $entry = [ordered]@{Session=$Session; Task=$Task; Scope=$Scope; PID=$PID; Created=$now; Heartbeat=$now
            TokenHash=Get-LockDigest $env:RIDGE_LOCK_TOKEN}
        $stream = [IO.File]::Open($LockFile, 'CreateNew','Write','None')
        try { $stream.Write([Text.Encoding]::UTF8.GetBytes(($entry | ConvertTo-Json))) }
        finally { $stream.Dispose() }
        return $true
    }
    if (!$acquired) {
        if ($NoWait) { throw 'code.lock busy' }
        Start-Sleep -Seconds 15
    }
} until ($acquired)
Write-Host "Locked by $Session. Re-read the handoff and affected files."
if (Test-Path "$LockRoot/.llm/current_patch.md") { Get-Content "$LockRoot/.llm/current_patch.md" }
