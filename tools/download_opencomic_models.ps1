# Downloads the OpenComic AI models converted for NeeView (each generation's "Very fast" tier, plus
# artifact-removal fast-v3 for comparison) into original-filters\opencomic-ai\<type>\.
# Source: the repository and commit the OpenComic app itself downloads from; fast-v3 only exists in
# the training repository.
$ErrorActionPreference = 'Stop'
$ws = Split-Path $PSScriptRoot
$dest = Join-Path $ws 'original-filters\opencomic-ai'
$base = 'https://raw.githubusercontent.com/ollm/opencomic-ai-models/d4b4d4e37c7733427a1a8b826d16394703f9a262/models'
$models = @{
    'upscale' = @('opencomic-ai-upscale-2x-compact', 'opencomic-ai-upscale-3x-compact', 'opencomic-ai-upscale-4x-compact',
                  'opencomic-ai-upscale-2x-compact-v2', 'opencomic-ai-upscale-3x-compact-v2', 'opencomic-ai-upscale-4x-compact-v2',
                  'opencomic-ai-upscale-2x-fast-v3', 'opencomic-ai-upscale-3x-fast-v3', 'opencomic-ai-upscale-4x-fast-v3')
    'descreen' = @('opencomic-ai-descreen-hard-compact', 'opencomic-ai-descreen-hard-compact-v2', 'opencomic-ai-descreen-hard-fast-v3-256')
    'artifact-removal' = @('opencomic-ai-artifact-removal-compact', 'opencomic-ai-artifact-removal-compact-v2', 'opencomic-ai-artifact-removal-balanced-v3-ps')
}
foreach ($type in $models.Keys) {
    New-Item -ItemType Directory -Force (Join-Path $dest $type) | Out-Null
    foreach ($name in $models[$type]) {
        foreach ($ext in '.param', '.bin') {
            $out = Join-Path $dest "$type\$name$ext"
            if (-not (Test-Path $out)) { Invoke-WebRequest -UseBasicParsing -Uri "$base/$type/models/$name$ext" -OutFile $out }
        }
    }
}
$training = 'https://raw.githubusercontent.com/ollm/opencomic-ai-training/master/models/V3/artifact-removal/ncnn/opencomic-ai-artifact-removal-fast-v3-600000'
foreach ($ext in '.param', '.bin') {
    $out = Join-Path $dest "artifact-removal\opencomic-ai-artifact-removal-fast-v3$ext"
    if (-not (Test-Path $out)) { Invoke-WebRequest -UseBasicParsing -Uri "$training$ext" -OutFile $out }
}
Get-ChildItem $dest -Recurse -File | Select-Object @{n='File'; e={$_.FullName.Substring($dest.Length + 1)}}, Length | Format-Table -AutoSize | Out-String -Width 200
