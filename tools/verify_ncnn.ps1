# Converts one ncnn model, runs it with NeeView's runner (srcli) and with the official ncnn on the test
# images, and compares the results.
#   verify_ncnn.ps1 -Model <path\name.param> [-Out <effects folder>] [-Weights icb|literal] [-Storage 16|32] [-Scale N]
param(
    [Parameter(Mandatory)] [string] $Model,
    [string] $Out = (Join-Path (Split-Path $PSScriptRoot) 'build\opencomic-ai'),
    [string] $Weights = 'icb',
    [int] $Storage = 16,
    [string] $When = '',
    [string] $Suffix = ''
)
$ErrorActionPreference = 'Stop'
$ws = Split-Path $PSScriptRoot
$name = [IO.Path]::GetFileNameWithoutExtension($Model)
$effectName = "$name$Suffix"
$py = Join-Path $ws '.venv-ncnn\Scripts\python.exe'
$srcli = Join-Path $ws 'tools\srcli\bin\Release\net10.0-windows\srcli.exe'
$refDir = Join-Path $ws "reference\opencomic-ai\$effectName"
New-Item -ItemType Directory -Force $refDir | Out-Null

$convertArgs = @("$ws\tools\convert_ncnn.py", $Model, (Join-Path $Out "$effectName.hlsl"), '--desc', $effectName, '--weights', $Weights, '--storage', $Storage,
    '--source', 'https://github.com/ollm/opencomic-ai-models')
if ($When) { $convertArgs += @('--when', $When) }
& python -I @convertArgs
if ($LASTEXITCODE -ne 0) { throw "conversion failed" }

foreach ($img in Get-ChildItem "$ws\reference\input\*.png") {
    $ours = Join-Path $refDir "$($img.BaseName).ours.png"
    $ref = Join-Path $refDir "$($img.BaseName).ncnn.png"
    # Scale 4 is enough to run any of the models (the effect's own output size decides the result).
    $r = & $srcli run --effects $Out --chain $effectName --scale 4 --cache "$env:TEMP\nv-shadercache" $img.FullName $ours 2>&1 | Select-Object -Last 1
    if (-not (Test-Path $ref)) { & $py -I "$ws\tools\ncnn_reference.py" $Model $img.FullName $ref | Out-Null }
    $c = & python -I "$ws\tools\compare.py" $ref $ours
    "{0,-10} {1}  | {2}" -f $img.BaseName, $c, ($r -replace '^.*?: ', '')
}
