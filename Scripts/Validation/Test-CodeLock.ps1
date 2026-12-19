$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../..").Path
$test="$root/Saved/Temp/Tests/Lock-$([guid]::NewGuid().ToString('N'))"
$null=[IO.Directory]::CreateDirectory("$test/Scripts")
Copy-Item -LiteralPath "$root/Scripts/Coordination" "$test/Scripts" -Recurse
$dir="$test/Scripts/Coordination"
$old=$env:RIDGE_LOCK_TOKEN
try {
    $env:RIDGE_LOCK_TOKEN=[guid]::NewGuid().ToString()
    & "$dir/Enter-CodeLock.ps1" -Task First -Scope Test
    $owner=$env:RIDGE_LOCK_TOKEN
    $env:RIDGE_LOCK_TOKEN=[guid]::NewGuid().ToString()
    $note=@{Files='test';Changes='none';Impact='none';Build='failed';Checks='test';Remaining='none';Next='none'}
    $rejected=0
    try { & "$dir/Enter-CodeLock.ps1" -Task Second -Scope Test -NoWait } catch { if ($_ -notmatch 'busy') {throw}; $rejected++ }
    try { & "$dir/Exit-CodeLock.ps1" @note } catch { if ($_ -notmatch 'Acquire code.lock') {throw}; $rejected++ }
    try { & "$dir/Get-CodeLock.ps1" -Heartbeat } catch { if ($_ -notmatch 'Acquire code.lock') {throw}; $rejected++ }
    if ($rejected -ne 3) { throw 'Foreign token accepted' }
    $job=Start-Job -ScriptBlock {
        param($dir)
        $env:RIDGE_LOCK_TOKEN=[guid]::NewGuid().ToString()
        & "$dir/Enter-CodeLock.ps1" -Task Next -Scope Test
        & "$dir/Exit-CodeLock.ps1" -Files test -Changes none -Impact none -Build success -Checks OK -Remaining none -Next none
    } -ArgumentList $dir
    Start-Sleep -Seconds 3
    $env:RIDGE_LOCK_TOKEN=$owner
    if ((& "$dir/Get-CodeLock.ps1" -Heartbeat).Task -ne 'First') {throw 'Owner changed'}
    & "$dir/Exit-CodeLock.ps1" @note
    if (!(Wait-Job $job -Timeout 30)) { throw 'Waiter timed out' }
    Receive-Job $job -ErrorAction Stop
    if ((Test-Path "$test/code.lock") -or (Get-ChildItem "$test/.llm/patches").Count -ne 2 -or
        !(Select-String -LiteralPath "$test/.llm/current_patch.md" -Pattern 'success' -Quiet)) {throw 'Handoff lost'}
    Write-Host "Lock contention, ownership, heartbeat and both handoffs OK: $test"
} finally { $env:RIDGE_LOCK_TOKEN=$old }
