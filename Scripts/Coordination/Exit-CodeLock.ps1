[CmdletBinding()]
param([Parameter(Mandatory)][string]$Files,[Parameter(Mandatory)][string]$Changes,
      [Parameter(Mandatory)][string]$Impact,[Parameter(Mandatory)][string]$Build,
      [Parameter(Mandatory)][string]$Checks,[Parameter(Mandatory)][string]$Remaining,
      [Parameter(Mandatory)][string]$Next,[string]$Package='无')
. "$PSScriptRoot/CodeLock.ps1"
Invoke-LockOperation {
    $owner = Assert-CodeOwner
    $dir = "$LockRoot/.llm"
    $null = [IO.Directory]::CreateDirectory("$dir/patches")
    $id = [datetime]::UtcNow.ToString('yyyyMMdd-HHmmss-fffffff')
    $note = @"
# $($owner.Task)

$id UTC · $($owner.Session) · 开始于 $($owner.Created)

- 文件　$Files
- 改动　$Changes
- 影响　$Impact
- 构建　$Build
- 验证　$Checks
- 遗留　$Remaining
- 交付　$Package
- 后续　$Next
"@
    $archive = "$dir/patches/$id.md"
    [IO.File]::WriteAllText($archive, $note)
    [IO.File]::Copy($archive,"$dir/$id.tmp")
    [IO.File]::Move("$dir/$id.tmp","$dir/current_patch.md",$true)
    [IO.File]::Delete($LockFile)
}
Remove-Item Env:RIDGE_LOCK_TOKEN
