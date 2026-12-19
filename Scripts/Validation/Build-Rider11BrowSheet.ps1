[CmdletBinding(DefaultParameterSetName='Midface')]
param(
    [Parameter(Mandatory)] [string] $ReviewDirectory,
    [Parameter(ParameterSetName='Midface')] [switch] $Midface,
    [Parameter(ParameterSetName='Portrait')] [switch] $Portrait,
    [Parameter(ParameterSetName='Lips')] [switch] $Lips,
    [string[]] $Labels
)

# Inspect a 4K frontal batch at the same pupil separation as the local portrait.
# Only create a review sheet. Never overwrite any original photo or render.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$directory = (Resolve-Path -LiteralPath $ReviewDirectory).Path
$report = Get-Content -LiteralPath (Join-Path $directory 'report.json') -Raw | ConvertFrom-Json
if ($report.status -ne 'complete' -or ($report.resolution -join 'x') -ne '3840x2160') {
    throw 'Use a completed Rider11 4K eyebrow review.'
}
if (($report.views[0] -join ',') -ne 'front,1,90,108,165') {
    throw 'Use the fixed Rider11 frontal camera. Other cameras need new eye positions.'
}
$reference = (Resolve-Path (Join-Path $PSScriptRoot '../../Research/Characters/Promoters/尽墨for车/01-user-promoter-portrait.png')).Path
if ((Get-FileHash $reference).Hash -ne $report.input.photo_sha256) {
    throw 'The reference changed. Check eye positions again.'
}

# Approximate pupil midpoint and separation measured in the original image files.
$rows = @([pscustomobject]@{ Label='Photo'; File=$reference; X=654; Y=331; Span=120 })
foreach ($label in $Labels) {
    if ($label -notin $report.assets.PSObject.Properties.Name) {
        throw "No such asset in this review: $label"
    }
}
foreach ($entry in $report.assets.PSObject.Properties) {
    if ($Labels -and $entry.Name -notin $Labels) { continue }
    if ($entry.Value.asset -notmatch '^/Game/CharacterReview/Rider11MetaHumanV\d+$' -or
        -not $entry.Value.images.front) {
        throw "Expected a Rider11 frontal capture for $($entry.Name)."
    }
    $rows += [pscustomobject]@{
        Label=$entry.Name.ToUpper()
        File=(Join-Path $directory $entry.Value.images.front)
        X=1919; Y=1100; Span=466
    }
}
if ($Midface -or $Portrait) {
    # Include the zygoma, nostrils and lip line at 256 pixels per pupil separation.
    $height = if ($Portrait) { 608 } else { 520 }
    $sheet = [Drawing.Bitmap]::new(($rows.Count * 776), (44 + $height))
    $output = if ($Portrait) { 'portrait.png' } else { 'midface.png' }
} else {
    $sheet = [Drawing.Bitmap]::new(1020, $rows.Count * 272)
    $output = if ($Lips) { 'lips.png' } else { 'brows.png' }
}
$graphics = [Drawing.Graphics]::FromImage($sheet)
$font = [Drawing.Font]::new('Segoe UI', 15)
try {
    $graphics.Clear([Drawing.Color]::FromArgb(26, 27, 29))
    $graphics.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $index = 0
    foreach ($row in $rows) {
        $image = [Drawing.Bitmap]::new($row.File)
        try {
            if ($Midface -or $Portrait) {
                $source = [Drawing.RectangleF]::new(
                    ($row.X - 1.5 * $row.Span), ($row.Y - .6875 * $row.Span),
                    (3 * $row.Span), ($height * $row.Span / 256))
                $dest = [Drawing.RectangleF]::new((776 * $index + 4), 40, 768, $height)
                $graphics.DrawString($row.Label, $font, [Drawing.Brushes]::White, ($dest.X + 10), 6)
            } else {
                # Keep the same magnification for both detail strips.
                $offset = if ($Lips) { .87 } else { -.585 }
                $source = [Drawing.RectangleF]::new(
                    ($row.X - 1.4 * $row.Span), ($row.Y + $offset * $row.Span),
                    (2.8 * $row.Span), (.825 * $row.Span))
                $dest = [Drawing.RectangleF]::new(100, (272 * $index + 4), 896, 264)
                $graphics.DrawString($row.Label, $font, [Drawing.Brushes]::White, 18, ($dest.Y + 116))
            }
            $graphics.DrawImage($image, $dest, $source, [Drawing.GraphicsUnit]::Pixel)
        } finally {
            $image.Dispose()
        }
        $index++
    }
    $sheet.Save((Join-Path $directory $output), [Drawing.Imaging.ImageFormat]::Png)
} finally {
    $font.Dispose()
    $graphics.Dispose()
    $sheet.Dispose()
}
