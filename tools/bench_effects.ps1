# Measures the run time of each effect of a folder on a test image (second run, so that compiling and
# the driver's first translation are not counted). The image is made from reference\input\lineart.png.
#   bench_effects.ps1 -Effects <folder> [-Width 1000] [-Height 1500] [-Scale 2]
param(
    [Parameter(Mandatory)] [string] $Effects,
    [int] $Width = 1000,
    [int] $Height = 1500,
    [double] $Scale = 2
)
$ErrorActionPreference = 'Continue'
$ws = Split-Path $PSScriptRoot
$srcli = Join-Path $ws 'tools\srcli\bin\Release\net10.0-windows\srcli.exe'
$tmp = Join-Path $env:TEMP 'nv-bench'
New-Item -ItemType Directory -Force $tmp | Out-Null
$img = Join-Path $tmp "bench_${Width}x$Height.png"
if (-not (Test-Path $img)) {
    & python -I -c "from PIL import Image; Image.open(r'$ws\reference\input\lineart.png').convert('RGB').resize(($Width, $Height), Image.LANCZOS).save(r'$img')"
}
foreach ($file in Get-ChildItem $Effects -Filter *.hlsl | Sort-Object Name) {
    $id = $file.BaseName
    $times = foreach ($k in 1, 2) {
        $line = & $srcli run --effects $Effects --chain $id --scale $Scale --cache "$env:TEMP\nv-shadercache" $img (Join-Path $tmp "$id.png") 2>&1 | Select-Object -Last 1
        if ($line -match 'run (\d+) ms') { [int]$matches[1] } else { -1 }
    }
    $out = if ($line -match '-> (\d+x\d+)') { $matches[1] } else { '?' }
    "{0,-48} {1,-10} {2,6} ms   (first run {3} ms)" -f $id, $out, $times[1], $times[0]
}
