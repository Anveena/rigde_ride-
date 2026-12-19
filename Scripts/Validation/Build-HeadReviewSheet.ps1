param(
    [Parameter(Mandatory)] [string] $ReviewDirectory
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$directory = (Resolve-Path -LiteralPath $ReviewDirectory).Path
$report = Get-Content -LiteralPath (Join-Path $directory 'report.json') -Raw | ConvertFrom-Json
if ($report.status -ne 'complete') {
    throw 'The MetaHuman capture must finish before building the review sheet.'
}

$views = @($report.views | ForEach-Object { $_[0] })
$entries = @($report.assets.PSObject.Properties)
$tileSize = 310
$tileWidth = [int][Math]::Round($tileSize * $report.resolution[0] / $report.resolution[1])
$headerHeight = 29
$rowHeight = $tileSize + $headerHeight
$sheet = [Drawing.Bitmap]::new($tileWidth * $views.Count, $rowHeight * $entries.Count)
$graphics = [Drawing.Graphics]::FromImage($sheet)
$font = [Drawing.Font]::new('Segoe UI', 12)
$checks = [System.Collections.Generic.List[object]]::new()

try {
    $graphics.Clear([Drawing.Color]::FromArgb(22, 22, 23))
    $graphics.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    for ($row = 0; $row -lt $entries.Count; $row++) {
        $entry = $entries[$row]
        for ($column = 0; $column -lt $views.Count; $column++) {
            $view = $views[$column]
            $file = Join-Path $directory $entry.Value.images.$view
            $image = [Drawing.Bitmap]::new($file)
            try {
                $lit = 0
                $sampleCount = 0
                $headAtUpperEdge = $false
                $stride = [Math]::Max(1, [Math]::Floor($image.Width / 48))
                for ($y = 0; $y -lt $image.Height; $y += $stride) {
                    for ($x = 0; $x -lt $image.Width; $x += $stride) {
                        $pixel = $image.GetPixel($x, $y)
                        $sampleCount++
                        if ([Math]::Max($pixel.R, [Math]::Max($pixel.G, $pixel.B)) -gt 24) {
                            $lit++
                            if ($y -eq 0 -and $x -gt $image.Width / 4 -and $x -lt $image.Width * .75) {
                                $headAtUpperEdge = $true
                            }
                        }
                    }
                }
                $checks.Add([pscustomobject]@{
                    asset = $entry.Name
                    view = $view
                    width = $image.Width
                    height = $image.Height
                    subject_coverage = [Math]::Round($lit / $sampleCount, 4)
                    near_black = ($lit / $sampleCount -lt .04)
                    touches_top_center = $headAtUpperEdge
                })

                $left = $column * $tileWidth
                $top = $row * $rowHeight
                $graphics.DrawString("$($entry.Name) / $view", $font, [Drawing.Brushes]::White, $left + 9, $top + 4)
                $graphics.DrawImage($image, $left, $top + $headerHeight, $tileWidth, $tileSize)
            }
            finally {
                $image.Dispose()
            }
        }
    }
    $sheet.Save((Join-Path $directory 'comparison.png'), [Drawing.Imaging.ImageFormat]::Png)
    ConvertTo-Json -InputObject $checks -Depth 4 | Set-Content -LiteralPath (Join-Path $directory 'image-checks.json') -Encoding utf8
    $checks | Where-Object { $_.near_black -or $_.touches_top_center } | Format-Table -AutoSize
}
finally {
    $font.Dispose()
    $graphics.Dispose()
    $sheet.Dispose()
}
