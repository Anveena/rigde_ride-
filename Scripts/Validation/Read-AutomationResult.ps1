# A UE selector may expand to many cases. Count only complete, named results.
[CmdletBinding()]
param([Parameter(Mandatory)][string]$LogText, [Parameter(Mandatory)][string]$Tests)

$discovery = [regex]::Match($LogText, 'LogAutomationCommandLine: Display: Found (\d+) automation tests? based on')
$expected = [int]$discovery.Groups[1].Value
$names = @([regex]::Matches($LogText, 'LogAutomationCommandLine: Display: [ \t]*\t[ \t]*([^\r\n]+)') |
    ForEach-Object { $_.Groups[1].Value.Trim() } | Sort-Object -Unique)
$successes = @([regex]::Matches($LogText, 'Test Completed\. Result=\{Success\}[^\r\n]*? Path=\{([^}]+)\}') |
    ForEach-Object { $_.Groups[1].Value } | Sort-Object -Unique)

$missing = @($names | Where-Object { $_ -notin $successes })
foreach ($filter in $Tests.Split('+')) {
    # An unknown selector can silently disappear even when other groups pass.
    if ($filter -notin $names -and !($names -like "$filter.*")) { $missing += $filter }
}
$complete = $expected -gt 0 -and $expected -eq $names.Count -and
    $successes.Count -eq $expected -and $missing.Count -eq 0 -and
    $LogText -notmatch 'Test Completed\. Result=\{(?!Success\})'
[pscustomobject]@{
    Complete = $complete
    Expected = $expected
    Successes = $successes.Count
    Missing = $missing -join ', '
}
