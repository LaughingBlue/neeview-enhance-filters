# NeeView enhance filters

English | [日本語](README.ja.md)

GPU filters for the enhance filter feature of [NeeView](https://github.com/neelabo/NeeView): AI upscaling,
descreening, artifact removal, sharpening and classic resamplers, as HLSL files in the NeeView filter
format. The tools that convert them from their original formats are included.

> **Alpha.** The enhance filter feature is not in an official NeeView release yet, and the filter format
> may still change. Filters of this repository need a NeeView build with the feature, filter format v1.

## Install

1. Download the repository or the zip of a release.
2. In NeeView, use **Open filter folder** in the enhance filter settings.
3. Copy what you need from the `filters` folder into that folder. Its subfolders appear as submenus.

The first use of a filter compiles it, which can take from under a second to a few minutes for the
largest ones. NeeView caches the result, so later uses start at once.

## Where to start

Times are for one page on an NVIDIA GeForce RTX 3060, 1000×1500 shown at 1440×2160.

| Use | Filter | Time |
|---|---|---|
| Comics and line art, best quality | `opencomic-ai/opencomic-ai-upscale-2x-compact-v2` | about 560 ms |
| Fast upscaling | `CuNNy2/CuNNy-4x16-NVL` | about 60 ms |
| Fast upscaling | `ACNet` | about 60 ms |
| Between the two | `CuNNy2/CuNNy-8x32-NVL` | about 150 ms |

Upscalers run only when the page is shown at more than 1.2 times its size. This condition is not a
NeeView rule: it is the `//!WHEN` line near the top of each upscaler file, added for performance. The
filters are plain text files, so you can change or delete that line, then use **Refresh filter list**
in NeeView. The condition is not part of the compiled shaders, so the change needs no recompilation.

### Example chains

Add the filters as layers in this order; the first one runs first.

| Chain | Use |
|---|---|
| `CuNNy2/CuNNy-8x32-NVL` | Upscaling, balancing quality and speed |
| `Anime4K/Anime4K_Restore_CNN_Soft_L` → `CuNNy2/CuNNy-4x12-NVL` | Gentle line restoration, then a fast upscale |
| `opencomic-ai/opencomic-ai-artifact-removal-compact-v2` → `CuNNy2/CuNNy-4x12-NVL` | JPEG noise removal, then a fast upscale |
| `opencomic-ai/opencomic-ai-descreen-hard-compact-v2` | Screentone removal, without upscaling |
| `opencomic-ai/opencomic-ai-artifact-removal-compact-v2` → `opencomic-ai/opencomic-ai-upscale-2x-compact-v2` | JPEG noise removal, then a high-quality upscale; the heaviest |

The restoration, noise and screentone removal filters run at every display size; only the upscalers wait
for the 1.2 times.

## Contents

| Path | Contents |
|---|---|
| `filters/` | The filters. The folder layout is the filter IDs |
| `docs/FORMAT.md` | The NeeView filter format v1 |
| `tools/` | Conversion and verification tools |
| `original-filters/ported/` | Filters written directly in the NeeView format; the sources of their files in `filters/` |
| `THIRD-PARTY-NOTICES.md`, `LICENSES/` | The origin and license of each filter |

## Licenses

Each filter keeps the license of the work it comes from; see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
The files written for this repository, the tools included, are licensed under the GNU General Public
License version 3 or later ([LICENSE](LICENSE)). `Ani4Kv2_ArtCNN_C4F32_i2` has model weights for
non-commercial use only (CC BY-NC 4.0).

## Making the filters

Flow: `original-filters/` → `tools/convert_all.ps1` → `build/` → `tools/make_filter_pack.ps1` with the
list `tools/filters.txt` → `filters/`. Both outputs are written again from scratch on every run; never
edit them by hand.

The original files are not in the repository. Put them in `original-filters/`:

| Folder | Contents |
|---|---|
| `Anime4K/` | The Anime4K GLSL files of [mpv_PlayKit](https://github.com/hooke007/mpv_PlayKit) |
| `Magpie/` | The `effects` folder of [Magpie](https://github.com/Blinue/Magpie) v0.10.4, plus the generated `CuNNy2/*.hlsl` of [CuNNy](https://github.com/funnyplanter/CuNNy) |
| `opencomic-ai/` | The ncnn models of [opencomic-ai-models](https://github.com/ollm/opencomic-ai-models); `tools/download_opencomic_models.ps1` downloads them |

Requirements: Windows, PowerShell, Python 3 with `numpy` and `Pillow` (`tools/requirements.txt`). Python
runs with `-I`.

```powershell
& .\tools\convert_all.ps1           # build\ (a few minutes)
& .\tools\make_filter_pack.ps1      # filters\; -Zip also writes neeview-enhance-filters.zip
```

### Verification

`tools/srcli` is a command-line front end of NeeView's filter runner (`srcli check`, `srcli run`). It
references `NeeView.EnhanceFilters` of a NeeView source tree at `..\NeeView`, next to this repository.

```powershell
$nuget = '-p:RestoreAdditionalProjectSources=https://api.nuget.org/v3/index.json'
dotnet build .\tools\srcli -c Release $nuget
& .\tools\srcli\bin\Release\net10.0-windows\srcli.exe check --effects .\filters --cache "$env:TEMP\nv-shadercache"
```

- `tools/verify.py`: compares the converted Anime4K filters with reference images rendered by mpv
  (`tools/mpv_reference.py`).
- `tools/cunny_reference.py`: a numpy implementation of the CuNNy filters, compared with `tools/compare.py`.
- `tools/verify_ncnn.ps1`, `tools/convert_opencomic_all.ps1`: compare the converted opencomic-ai models
  with the official ncnn runtime. They need a venv in `.venv-ncnn` with the packages of
  `tools/requirements.txt` (`ncnn` installed with `--no-deps`).
- `tools/gpu_resample_check.py`: compares the `GPU_*` resamplers with a numpy reference.
- `tools/make_test_images.py` makes the synthetic test images in `reference/input/`; `reference/` is
  not kept in the repository.
