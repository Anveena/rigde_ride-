param([switch]$Heartbeat)
. "$PSScriptRoot/CodeLock.ps1"
Invoke-LockOperation {
    if ($Heartbeat) {
        $owner = Assert-CodeOwner
        $owner.Heartbeat = [datetime]::UtcNow.ToString('o')
        Write-CodeMetadata $owner $LockFile
    } else { $owner = Read-CodeOwner }
    if ($owner) { $owner | Select-Object Session,Task,Scope,PID,Created,Heartbeat }
}
