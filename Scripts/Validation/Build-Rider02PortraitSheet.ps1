param(
    [Parameter(Mandatory)] [string] $ReviewDirectory,
    [switch] $ModelsOnly
)

# Static comparison only. Align the portraits and the UE captures by eye spacing.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$dir = (Resolve-Path -LiteralPath $ReviewDirectory).Path
$report = Get-Content (Join-Path $dir 'report.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($report.status -ne 'complete' -or $report.input.phase -notin @('review','final','studio') -or
    ($report.resolution -join 'x') -ne '3840x2160' -or $report.views.Count -ne 15) {
    throw 'Expected the completed Rider02 4K review.'
}
$base = Join-Path $PSScriptRoot '../../Research/Characters/Bikes/Jackson Goldstone'
foreach ($ref in $report.input.refs) {
    if ((Get-FileHash (Join-Path $base $ref.file)).Hash -ne $ref.sha256) { throw $ref.file }
}
$tiles = @(
    @('UCI', (Join-Path $base '03-uci-headshot.png'), 292, 151, 51),
    @('Syndicate', (Join-Path $base '01-syndicate-portrait.jpg'), 1408, 1583, 564)
)
if ($report.input.phase -eq 'studio' -and $report.input.refs.file -contains '04-uci-cap.png') {
    $tiles += ,@('UCI / cap', (Join-Path $base '04-uci-cap.png'), 300, 146, 58)
}
if ($ModelsOnly) { $tiles = @() }
foreach ($item in $report.assets.PSObject.Properties) {
    if ($item.Value.asset -notmatch '^/Game/CharacterReview/Rider02V\d+$' -or $item.Value.points.Count -ne 125) {
        throw "Unexpected asset or landmark layout in $($item.Name)"
    }
    foreach ($view in $report.views) {
        $img = [Drawing.Image]::FromFile((Join-Path $dir $item.Value.images.($view[0])))
        try {
            if ($img.Width -ne 3840 -or $img.Height -ne 2160) { throw $view[0] }
        } finally { $img.Dispose() }
    }
    $tiles += ,@($item.Name.ToUpper(), (Join-Path $dir $item.Value.images.front), 1919, 995, 420)
}
$sheet = [Drawing.Bitmap]::new((460 * $tiles.Count), 596)
$gfx = [Drawing.Graphics]::FromImage($sheet)
$font = [Drawing.Font]::new('Segoe UI',14)
try {
    $gfx.Clear([Drawing.Color]::FromArgb(26,27,29))
    $gfx.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $x = 4
    foreach ($tile in $tiles) {
        $img = [Drawing.Image]::FromFile($tile[1])
        try {
            $scale = $tile[4] / 125
            $rect = [Drawing.RectangleF]::new(($tile[2] - 226 * $scale), ($tile[3] - 248 * $scale),
                                             (452 * $scale), (556 * $scale))
            $gfx.DrawImage($img, [Drawing.RectangleF]::new($x,36,452,556), $rect, [Drawing.GraphicsUnit]::Pixel)
            $gfx.DrawString($tile[0],$font,[Drawing.Brushes]::White,($x + 8),4)
        } finally { $img.Dispose() }
        $x += 460
    }
    $output = if ($ModelsOnly) { 'models.png' } else { 'portraits.png' }
    $sheet.Save((Join-Path $dir $output),[Drawing.Imaging.ImageFormat]::Png)
} finally {
    $font.Dispose()
    $gfx.Dispose()
    $sheet.Dispose()
}
