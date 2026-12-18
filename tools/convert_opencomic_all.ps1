# Converts all downloaded OpenComic AI models into build\opencomic-ai and verifies each against
# the official ncnn (see verify_ncnn.ps1). Writes reference\opencomic-ai\summary.txt.
$ErrorActionPreference = 'Continue'
$ws = Split-Path $PSScriptRoot
$dl = Join-Path $ws 'original-filters\opencomic-ai'
$summary = Join-Path $ws 'reference\opencomic-ai\summary.txt'
New-Item -ItemType Directory -Force (Split-Path $summary) | Out-Null
"OpenComic AI conversion, $(Get-Date -Format s)" | Set-Content -Encoding UTF8 $summary
$upscaleWhen = 'TARGET_WIDTH > INPUT_WIDTH * 1.2 && TARGET_HEIGHT > INPUT_HEIGHT * 1.2'
foreach ($param in Get-ChildItem $dl -Recurse -Filter *.param | Sort-Object FullName) {
    $when = if ($param.Directory.Name -eq 'upscale') { $upscaleWhen } else { '' }
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $lines = & (Join-Path $PSScriptRoot 'verify_ncnn.ps1') -Model $param.FullName -When $when 2>&1 | ForEach-Object { $_.ToString() }
    "== $($param.BaseName)  ({0:n0} s)" -f $sw.Elapsed.TotalSeconds | Add-Content -Encoding UTF8 $summary
    $lines | ForEach-Object { "   $_" } | Add-Content -Encoding UTF8 $summary
}
Get-Content $summary
