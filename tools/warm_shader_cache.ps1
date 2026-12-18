# Compiles every effect of a NeeView filter folder into a NeeView shader cache (and runs it once on a
# small image so that the GPU driver's own cache is filled too), so that NeeView does not have to
# compile on first use. The cache key is the same as NeeView's because srcli uses the same library
# and the same file paths.
#   warm_shader_cache.ps1 -Root <filter root folder> -Cache <ShaderCache folder> [-Filter <subfolder>]
param(
    [Parameter(Mandatory)] [string] $Root,
    [Parameter(Mandatory)] [string] $Cache,
    [string] $Filter = ''
)
$ErrorActionPreference = 'Continue'
$ws = Split-Path $PSScriptRoot
$srcli = Join-Path $ws 'tools\srcli\bin\Release\net10.0-windows\srcli.exe'
$img = Join-Path $env:TEMP 'nv-warm-64.png'
if (-not (Test-Path $img)) { & python -I -c "from PIL import Image; Image.new('RGB', (64, 64), (128, 128, 128)).save(r'$img')" }
$dir = if ($Filter) { Join-Path $Root $Filter } else { $Root }
foreach ($file in Get-ChildItem $dir -Recurse -Filter *.hlsl | Sort-Object Length) {
    $id = [IO.Path]::ChangeExtension($file.FullName.Substring($Root.TrimEnd('\').Length + 1), $null).TrimEnd('.').Replace('\', '/')
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $line = & $srcli run --effects $Root --chain $id --scale 4 --cache $Cache $img (Join-Path $env:TEMP 'nv-warm-out.png') 2>&1 | Select-Object -Last 1
    "{0,-50} {1,6:n0} s  {2}" -f $id, $sw.Elapsed.TotalSeconds, ($line -replace '^.*?prepare', 'prepare')
}
