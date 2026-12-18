# Regenerates build\ from original-filters\: every NeeView-format filter we have.
# The folder is output only: it is deleted and written again, so never edit files in it.
#   build\Anime4K\       Anime4K GLSL converted (convert_anime4k.py) + ported\Anime4K
#   build\Magpie\        the selected Magpie effects (convert_magpie.py) + their includes
#   build\opencomic-ai\  the ncnn models (convert_ncnn.py)
# Takes a few minutes (the ncnn models are large). Python runs with -I.
param(
    [string] $Out = (Join-Path (Split-Path $PSScriptRoot) 'build')
)
$ErrorActionPreference = 'Stop'
$ws = Split-Path $PSScriptRoot
$src = Join-Path $ws 'original-filters'

# Every converted file states that it was modified and when (GPL-3.0 section 5(a) asks this of modified
# versions; it is kept for all files alike). Update the date when the conversion output changes.
$modified = '2026-12-14'
$modifiedNotice = "Modified ${modified}: converted to the NeeView filter format. See THIRD-PARTY-NOTICES.md for the licenses."

function Invoke-Python {
    & python -I @args
    if ($LASTEXITCODE -ne 0) { throw "python failed: $args" }
}

if (Test-Path $Out) { Remove-Item -LiteralPath $Out -Recurse -Force }
New-Item -ItemType Directory $Out | Out-Null

# --- Anime4K (mpv GLSL). Skipped: no single-file equivalent, ported by hand instead (AutoDownscalePre),
# or not convertible.
$skip = 'Anime4K_AIO_optQ', 'Anime4K_AutoDownscalePre_x2', 'Anime4K_AutoDownscalePre_x4', 'Anime4K_Restore_GAN_UL_CC',
    'Anime4K_Upscale_Deblur_DoG_x2', 'Anime4K_Upscale_DoG_x2', 'Anime4K_Upscale_DTD_x2', 'Anime4K_Denoise_Bilateral_Median'
$glsl = Get-ChildItem (Join-Path $src 'Anime4K') -Filter *.glsl | Where-Object { $skip -notcontains $_.BaseName } | ForEach-Object FullName
Invoke-Python "$ws\tools\convert_anime4k.py" --out (Join-Path $Out 'Anime4K') `
    --notice 'Obtained from mpv_PlayKit (https://github.com/hooke007/mpv_PlayKit); original work: Anime4K (https://github.com/bloc97/Anime4K).' `
    --notice $modifiedNotice @glsl

# --- Filters written directly in NeeView format: copied as they are.
$ported = Join-Path $src 'ported'
foreach ($f in Get-ChildItem $ported -Recurse -File) {
    $to = Join-Path $Out $f.FullName.Substring($ported.Length + 1)
    New-Item -ItemType Directory -Force (Split-Path $to) | Out-Null
    Copy-Item -LiteralPath $f.FullName -Destination $to
}

# --- Magpie effects: path under original-filters\Magpie, and the //!WHEN added for NeeView.
$up12 = 'TARGET_WIDTH > INPUT_WIDTH * 1.2 && TARGET_HEIGHT > INPUT_HEIGHT * 1.2'   # fixed-ratio upscalers
$up = 'TARGET_WIDTH > INPUT_WIDTH && TARGET_HEIGHT > INPUT_HEIGHT'                # any-ratio upscalers
$down = 'TARGET_WIDTH < INPUT_WIDTH && TARGET_HEIGHT < INPUT_HEIGHT'
$magpie = [ordered]@{
    'ACNet.hlsl' = $up12; 'Ani4Kv2_ArtCNN_C4F32_i2.hlsl' = $up12; 'Deband.hlsl' = ''; 'ImageAdjustment.hlsl' = ''
    'Jinc.hlsl' = ''; 'SGSR.hlsl' = $up; 'SSimDownscaler.hlsl' = $down
    'Anime4K\Anime4K_Denoise_Bilateral_Mean.hlsl' = ''; 'Anime4K\Anime4K_Denoise_Bilateral_Median.hlsl' = ''
    'Anime4K\Anime4K_Denoise_Bilateral_Mode.hlsl' = ''; 'Anime4K\Anime4K_Thin_HQ.hlsl' = ''
    'Anime4K\Anime4K_Upscale_GAN_x2_M.hlsl' = $up12; 'Anime4K\Anime4K_Upscale_GAN_x2_S.hlsl' = $up12
    'Anime4K\Anime4K_Upscale_GAN_x3_L.hlsl' = $up12
    'CAS\CAS.hlsl' = ''; 'CAS\CAS_Scaling.hlsl' = $up
    'CuNNy2\CuNNy-3x12-NVL.hlsl' = $up12; 'CuNNy2\CuNNy-4x12-NVL.hlsl' = $up12; 'CuNNy2\CuNNy-4x16-NVL.hlsl' = $up12
    'CuNNy2\CuNNy-4x24-NVL.hlsl' = $up12; 'CuNNy2\CuNNy-4x32-NVL.hlsl' = $up12; 'CuNNy2\CuNNy-8x32-NVL.hlsl' = $up12
    'CuNNy2\CuNNy-fast-NVL.hlsl' = $up12; 'CuNNy2\CuNNy-faster-NVL.hlsl' = $up12; 'CuNNy2\CuNNy-veryfast-NVL.hlsl' = $up12
    'FSR\FSR_EASU.hlsl' = $up; 'FSR\FSR_RCAS.hlsl' = ''
    'FSRCNNX\FSRCNNX.hlsl' = $up12; 'FSRCNNX\FSRCNNX_LineArt.hlsl' = $up12
    'NIS\NVSharpen.hlsl' = ''
    'NNEDI3\NNEDI3_nns32_win8x4.hlsl' = $up12; 'NNEDI3\NNEDI3_nns64_win8x4.hlsl' = $up12
    'Pixel Art\MMPX.hlsl' = $up12; 'Pixel Art\SharpBilinear.hlsl' = $up
    'Sharpen\AdaptiveSharpen.hlsl' = ''; 'Sharpen\FineSharp.hlsl' = ''; 'Sharpen\LCAS.hlsl' = ''; 'Sharpen\LumaSharpen.hlsl' = ''
    'xBRZ\xBRZ_2x.hlsl' = $up12; 'xBRZ\xBRZ_3x.hlsl' = $up12; 'xBRZ\xBRZ_4x.hlsl' = $up12; 'xBRZ\xBRZ_5x.hlsl' = $up12
    'xBRZ\xBRZ_6x.hlsl' = $up12; 'xBRZ\xBRZ_Freescale.hlsl' = $up
}
# The work each effect is based on, as stated upstream: most Magpie ports keep only a link, not the
# original notices. Ani4Kv2_ArtCNN, CuNNy2 and NNEDI3 carry their licenses in their own headers.
$a4k = 'Original work: Anime4K by bloc97 (https://github.com/bloc97/Anime4K), MIT License.'
$cas = 'Original work: FidelityFX CAS by Advanced Micro Devices, Inc. (https://github.com/GPUOpen-Effects/FidelityFX-CAS), MIT License.'
$fsr = 'Original work: FidelityFX Super Resolution 1 by Advanced Micro Devices, Inc. (https://github.com/GPUOpen-Effects/FidelityFX-FSR), MIT License.'
$fsrcnnx = 'Original work: FSRCNNX by igv (https://github.com/igv/FSRCNN-TensorFlow), GPL-3.0.'
$xbrz = 'Original work: xBRZ shaders by the DeSmuME team, from libretro common-shaders (https://github.com/libretro/common-shaders), GPL-2.0-or-later.'
$noLicense = 'no license is stated there.'
$magpieWork = @{
    'ACNet.hlsl' = 'Original work: ACNetGLSL by TianZer (https://github.com/TianZerL/ACNetGLSL), MIT License.'
    'Deband.hlsl' = "Original work: deband.glsl by haasn (https://github.com/haasn/gentoo-conf); $noLicense"
    'ImageAdjustment.hlsl' = "Original work: image-adjustment.slang from libretro slang-shaders (https://github.com/libretro/slang-shaders); $noLicense"
    'Jinc.hlsl' = 'Original work: jinc2.cg by Hyllian/Jararaca, from libretro common-shaders (https://github.com/libretro/common-shaders), GPL-2.0-or-later.'
    'SGSR.hlsl' = 'Original work: Snapdragon Game Super Resolution by Qualcomm Innovation Center, Inc. (https://github.com/SnapdragonStudios/snapdragon-gsr), BSD-3-Clause (notice below).'
    'SSimDownscaler.hlsl' = 'Original work: SSimDownscaler by igv (https://gist.github.com/igv/36508af3ffc84410fe39761d6969be10), LGPL-3.0-or-later.'
    'CAS\CAS.hlsl' = $cas; 'CAS\CAS_Scaling.hlsl' = $cas
    'FSR\FSR_EASU.hlsl' = $fsr; 'FSR\FSR_RCAS.hlsl' = $fsr
    'FSRCNNX\FSRCNNX.hlsl' = $fsrcnnx; 'FSRCNNX\FSRCNNX_LineArt.hlsl' = $fsrcnnx
    'NIS\NVSharpen.hlsl' = 'Original work: NVIDIA Image Scaling (https://github.com/NVIDIAGameWorks/NVIDIAImageScaling), MIT License (notice in NIS_Scaler.hlsli).'
    'Pixel Art\MMPX.hlsl' = "Original work: MMPX by Morgan McGuire and Mara Gagiu (https://casual-effects.com/research/McGuire2021PixelArt/); $noLicense"
    'Pixel Art\SharpBilinear.hlsl' = 'Original work: sharp-bilinear.cg by Themaister, from libretro common-shaders (https://github.com/libretro/common-shaders), public domain.'
    'Sharpen\AdaptiveSharpen.hlsl' = 'Original work: adaptive-sharpen by bacondither, from libretro slang-shaders (https://github.com/libretro/slang-shaders), BSD license (notice below).'
    # Non-ASCII written as a char code: this script has no BOM, so Windows PowerShell would misread it.
    'Sharpen\FineSharp.hlsl' = "Original work: FineSharp by Did$([char]0xE9)e (https://forum.doom9.org/showthread.php?t=171346); $noLicense"
    'Sharpen\LCAS.hlsl' = 'Original work: Magpie, based on FidelityFX CAS by Advanced Micro Devices, Inc. (https://github.com/GPUOpen-Effects/FidelityFX-CAS), MIT License.'
    'Sharpen\LumaSharpen.hlsl' = 'Original work: LumaSharpen by CeeJay.dk, from SweetFX (https://github.com/CeeJayDK/SweetFX), MIT License.'
}
foreach ($k in 'xBRZ_2x', 'xBRZ_3x', 'xBRZ_4x', 'xBRZ_5x', 'xBRZ_6x', 'xBRZ_Freescale') { $magpieWork["xBRZ\$k.hlsl"] = $xbrz }
# BSD notices must stay in the source file itself, but the Magpie ports dropped them: embedded again.
$magpieEmbedded = @{
    'SGSR.hlsl' = 'BSD-3-Clause-snapdragon-gsr.txt'
    'Sharpen\AdaptiveSharpen.hlsl' = 'BSD-2-Clause-adaptive-sharpen.txt'
}
# Included by the effects above; copied as they are.
$magpieIncludes = 'NIS\NIS_Scaler.hlsli', 'NNEDI3\prescalers.hlsli'

$magpieSrc = Join-Path $src 'Magpie'
$magpieOut = Join-Path $Out 'Magpie'
foreach ($rel in $magpie.Keys) {
    $to = Join-Path $magpieOut $rel
    New-Item -ItemType Directory -Force (Split-Path $to) | Out-Null
    $a = @("$ws\tools\convert_magpie.py", (Join-Path $magpieSrc $rel), $to)
    if ($magpie[$rel]) { $a += @('--when', $magpie[$rel]) }
    # The CuNNy2 effects were generated by CuNNy itself, not taken from Magpie.
    $origin = if ($rel -like 'CuNNy2\*') { 'Obtained from CuNNy (https://github.com/funnyplanter/CuNNy).' }
        else { 'Obtained from Magpie v0.10.4 (https://github.com/Blinue/Magpie), which distributes it under GPL-3.0.' }
    $a += @('--notice', $origin)
    $work = if ($rel -like 'Anime4K\*') { $a4k } else { $magpieWork[$rel] }
    if ($work) { $a += @('--notice', $work) }
    $a += @('--notice', $modifiedNotice)
    if ($magpieEmbedded[$rel]) { $a += @('--notice-file', (Join-Path $ws "LICENSES\$($magpieEmbedded[$rel])")) }
    Invoke-Python @a
}
foreach ($rel in $magpieIncludes) {
    Copy-Item -LiteralPath (Join-Path $magpieSrc $rel) -Destination (Join-Path $magpieOut $rel)
}

# --- OpenComic AI ncnn models (original-filters\opencomic-ai\<type>\*.param/.bin).
$ncnnOut = Join-Path $Out 'opencomic-ai'
New-Item -ItemType Directory $ncnnOut | Out-Null
foreach ($param in Get-ChildItem (Join-Path $src 'opencomic-ai') -Recurse -Filter *.param | Sort-Object FullName) {
    $a = @("$ws\tools\convert_ncnn.py", $param.FullName, (Join-Path $ncnnOut "$($param.BaseName).hlsl"),
        '--desc', $param.BaseName, '--weights', 'icb', '--storage', 16, '--source', 'https://github.com/ollm/opencomic-ai-models',
        '--notice', $modifiedNotice)
    if ($param.Directory.Name -eq 'upscale') { $a += @('--when', $up12) }
    Invoke-Python @a
}

Get-ChildItem $Out -Directory | ForEach-Object { "{0}: {1} files" -f $_.Name, (Get-ChildItem $_.FullName -Recurse -File).Count }
