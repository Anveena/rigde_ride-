param(
    [Parameter(Mandatory)] [string] $BeforeDirectory,
    [Parameter(Mandatory)] [string] $AfterDirectory,
    [Parameter(Mandatory)] [string] $OutputFile
)

# One-to-one pixel crops, using the same face and lighting for both columns.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$sheet = [Drawing.Bitmap]::new(1292, 1012)
$gfx = [Drawing.Graphics]::FromImage($sheet)
$font = [Drawing.Font]::new('Segoe UI', 14)
try {
    $gfx.Clear([Drawing.Color]::FromArgb(26,27,29))
    $row = 0
    foreach ($phase in 'Studio','Neutral') {
        $left = Get-Content "$BeforeDirectory/$phase/report.json" -Raw -Encoding UTF8 | ConvertFrom-Json
        $right = Get-Content "$AfterDirectory/$phase/report.json" -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($key in 'views','resolution','light_multiplier','rect_lights','exposure_offset') {
            if (($left.$key | ConvertTo-Json -Compress -Depth 8) -ne ($right.$key | ConvertTo-Json -Compress -Depth 8)) {
                throw "Capture mismatch in $key"
            }
        }
        $a = $left.assets.v20
        $b = $right.assets.v21
        if ($a.points.Count -ne 125 -or $b.points.Count -ne 125 -or $a.camera_center_cm -ne $b.camera_center_cm -or
            ($a.surface | ConvertTo-Json -Compress) -ne ($b.surface | ConvertTo-Json -Compress)) {
            throw 'Different face settings'
        }
        for ($i=0; $i -lt 125; $i++) {
            for ($j=0; $j -lt 3; $j++) {
                if ([Math]::Abs($a.points[$i][$j] - $b.points[$i][$j]) -gt 0.0001) { throw "Face changed at $i" }
            }
        }
        $x = 4
        foreach ($tile in @(@('V20    1K', "$BeforeDirectory/$phase/$($a.images.front)"),
                            @('V21    4K', "$AfterDirectory/$phase/$($b.images.front)"))) {
            $img = [Drawing.Bitmap]::FromFile((Resolve-Path -LiteralPath $tile[1]).Path)
            try {
                if ($img.Width -ne 3840 -or $img.Height -ne 2160) { throw $tile[1] }
                $gfx.DrawString("$($tile[0])     /     $phase", $font, [Drawing.Brushes]::White, ($x+6), ($row+4))
                $gfx.DrawImage($img, [Drawing.Rectangle]::new($x, ($row+38), 640, 464),
                    1450, 861, 640, 464, [Drawing.GraphicsUnit]::Pixel)
            } finally { $img.Dispose() }
            $x += 644
        }
        $row += 506
    }
    $sheet.Save($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputFile),
        [Drawing.Imaging.ImageFormat]::Png)
} finally {
    $font.Dispose()
    $gfx.Dispose()
    $sheet.Dispose()
}
