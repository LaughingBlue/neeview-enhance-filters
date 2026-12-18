# NeeView filter format v1

The file format of NeeView enhance filters. Its structure follows the Magpie effect format (v4): a
Magpie effect usually needs only a new header and a few changes (§10). Extensions that NeeView needs are
marked "NeeView extension".

---

## 1. Overview

- One filter = one `.hlsl` file (UTF-8). It may `#include` `.hlsli` files in the same folder or a
  subfolder.
- Directive lines starting with `//!` split the file into **blocks**. To the HLSL compiler a directive
  line is only a comment.
- Everything after the directive name up to the end of the line is the value, so **a directive line
  cannot end with a `//` comment**. Put comments on their own lines; they may go between directives.
- A block starts with a block directive (`//!NEEVIEW EFFECT`, `//!PARAMETER`, `//!TEXTURE`,
  `//!SAMPLER`, `//!COMMON`, `//!PASS`) and runs to the next block directive. Inside a block, the
  block's directive lines come first, then the HLSL code.
- **Each pass is compiled on its own**, from: the prelude NeeView generates (§8) → the declarations of
  all parameters, textures and samplers → all `//!COMMON` blocks → the pass's block → the entry point
  NeeView generates.

Block order:

```
//!NEEVIEW EFFECT  (file directives)
//!PARAMETER       (0 or more)
//!TEXTURE         (at least INPUT and OUTPUT)
//!SAMPLER         (0 or more)
//!COMMON          (0 or more)
//!PASS            (1 or more, numbered from 1 without gaps)
```

---

## 2. File directives

Written in the first block (`//!NEEVIEW EFFECT`):

| Directive | Required | Meaning |
|---|---|---|
| `//!NEEVIEW EFFECT` | Yes | Must be the first line of the file |
| `//!VERSION 1` | Yes | Format version |
| `//!DESC <text>` | No | Description shown in the list; the file name is shown if omitted |
| `//!CAPABILITY FP16` | No | Allows half precision: the `MF` types become `min16float`; `float` if omitted |
| `//!WHEN <expression>` | No | **NeeView extension.** If the expression is false, the whole filter is skipped and its output is its input |
| `//!USE <name>, ...` | No | Accepted for Magpie compatibility and ignored: NeeView always provides every helper function |

---

## 3. Expressions

Used in `//!WIDTH`, `//!HEIGHT` and `//!WHEN`. Written as in C: numbers, `+ - * /`, parentheses,
comparisons (`< <= > >= == !=`), `&& || !`, and the functions `min max floor ceil round`.

| Variable | Meaning | Magpie |
|---|---|---|
| `INPUT_WIDTH`, `INPUT_HEIGHT` | Input size of this filter | Same |
| `OUTPUT_WIDTH`, `OUTPUT_HEIGHT` | Output size of this filter (the size of the `OUTPUT` texture); cannot be used in the size expressions of `OUTPUT` itself | Same |
| `TARGET_WIDTH`, `TARGET_HEIGHT` | **NeeView extension.** Final target size of the whole chain (the actual pixels on screen) | — |
| `SOURCE_WIDTH`, `SOURCE_HEIGHT` | **NeeView extension.** First input size of the whole chain (the original image) | — |

The result of a size expression is rounded to an integer, at least 1.

---

## 4. Parameters `//!PARAMETER`

Same as Magpie. One block per parameter; its last line is the HLSL variable declaration (`float` or
`int`):

```hlsl
//!PARAMETER
//!LABEL Strength
//!DEFAULT 0.5
//!MIN 0
//!MAX 1
//!STEP 0.01
float strength;
```

NeeView shows a slider for each parameter on the layer. The values are saved in the layer settings by
variable name and passed to the shader in a constant buffer.

---

## 5. Textures `//!TEXTURE`

```hlsl
//!TEXTURE
Texture2D INPUT;            // Required: the filter's input, provided by NeeView

//!TEXTURE
//!WIDTH INPUT_WIDTH * 2
//!HEIGHT INPUT_HEIGHT * 2
Texture2D OUTPUT;           // Required: the filter's output; the target size (TARGET) if WIDTH/HEIGHT are omitted

//!TEXTURE
//!WIDTH INPUT_WIDTH
//!HEIGHT INPUT_HEIGHT
//!FORMAT R16G16B16A16_FLOAT
Texture2D tex1;             // Intermediate texture

//!TEXTURE
//!SOURCE lut.dds
Texture2D lut;              // Loaded from a file relative to the filter (not implemented yet: an error when parsed)
```

- `//!FORMAT` takes the DXGI format name without the `DXGI_FORMAT_` prefix. Intermediate textures
  default to `R16G16B16A16_FLOAT`.
- NeeView decides the formats of `INPUT` and `OUTPUT`: the original image is uploaded as
  `B8G8R8A8_UNORM`, and layers pass `R16G16B16A16_FLOAT` to each other (to keep precision).

---

## 6. Samplers `//!SAMPLER`

```hlsl
//!SAMPLER
//!FILTER LINEAR
//!ADDRESS CLAMP
SamplerState sam;
```

| Directive | Values |
|---|---|
| `//!FILTER` | `POINT` or `LINEAR` (default) |
| `//!ADDRESS` | `CLAMP` (default) or `WRAP` |

---

## 7. Passes `//!PASS`

```hlsl
//!PASS 1
//!DESC Conv-4x3x3x3
//!STYLE PS
//!IN INPUT, tex1
//!OUT tex2
//!DEFERRED
```

| Directive | Meaning |
|---|---|
| `//!STYLE` | `PS` or `CS`; `CS` by default (as in Magpie) |
| `//!IN`, `//!OUT` | Textures read and written; a PS-style pass may have several outputs |
| `//!BLOCK_SIZE`, `//!NUM_THREADS` | CS style only |
| `//!DEFERRED` | NeeView extension, see below |

- Passes run in number order. A pass cannot read and write the same texture.
- **PS style:**
  - One output: `float4 Pass1(float2 pos)`
  - Several outputs: `void Pass1(float2 pos, out float4 t0, out float4 t1)`, in `//!OUT` order
  - `pos` is the normalized coordinate of the center of the current output pixel. NeeView runs the
    function in a compute shader wrapper (one thread per pixel); no real pixel shader pipeline is used.
- **CS style:** `void Pass1(uint2 blockStart, uint3 threadId)`. The pass's `//!OUT` textures are
  declared as `RWTexture2D<float4>` and can be written directly. The number of thread groups is
  `ceil(output width / BLOCK_SIZE) × ceil(output height / BLOCK_SIZE)`; the output size is that of the
  first `//!OUT` texture.
- **`//!DEFERRED` (NeeView extension):** the pass is postponed until every layer of the chain has run.
  Then `INPUT` is the final result of the chain and `OUTPUT` replaces the final result (same size). The
  intermediate textures of earlier passes of the same filter are still available. For filters that
  gather statistics early and correct at the end (for example Anime4K's Clamp_Highlights).
- If no non-deferred pass writes `OUTPUT`, the filter leaves the image unchanged at its own position
  (output = input).

---

## 8. Types and functions of the prelude

| Name | Meaning | Magpie |
|---|---|---|
| `MF`, `MF1`…`MF4`, `MF1x1`…`MF4x4` | The `min16float` types with `//!CAPABILITY FP16`, the `float` types otherwise | Same |
| Macro `MP_FP16` | Defined with `//!CAPABILITY FP16` | Same |
| Macros `MP_BLOCK_WIDTH`, `MP_BLOCK_HEIGHT`, `MP_NUM_THREADS_X`/`_Y`/`_Z` | Defined only in CS-style passes, from the pass's `//!BLOCK_SIZE` and `//!NUM_THREADS` | Same |
| `uint2 GetInputSize()`, `float2 GetInputPt()` | Size of `INPUT`, 1 / size | Same |
| `uint2 GetOutputSize()`, `float2 GetOutputPt()` | Size of `OUTPUT`, 1 / size | Same |
| `float2 GetScale()` | `OUTPUT` ÷ `INPUT` | Same |
| `uint2 Rmp8x8(uint id)` | Arranges thread numbers 0–63 as 8×8 | Same |
| `MulAdd(x, m, y)` | `mul(x, m) + y` (overloads for the vector and matrix sizes) | Same |
| `uint2 GetTargetSize()`, `uint2 GetSourceSize()` | **NeeView extension**, as in §3 | — |

---

## 9. Behavior NeeView guarantees

- Filters read gamma-encoded sRGB values with straight (not premultiplied) alpha.
- The alpha of the final output comes from the original image; alpha written by filters is ignored.
- A layer whose `//!WHEN` is false is skipped.
- An intermediate texture is released after its last read, and later passes (or the next page) reuse
  it. It is not cleared when reused, so a pass must write all of its output.
- The compile target is `cs_5_0`; NeeView generates the entry points.
- Filter files are read as UTF-8, so comments may use non-ASCII text.

---

## 10. Porting from Magpie

| Magpie | NeeView |
|---|---|
| `//!MAGPIE EFFECT` | `//!NEEVIEW EFFECT` |
| `//!VERSION 4` | `//!VERSION 1` |
| `//!SORT_NAME` | Remove (use `//!DESC` if needed) |
| `#include "StubDefs.hlsli"` (for editors only) | Remove |
| `OUTPUT` without a size = window size | = target size (the same meaning) |
| `GetFrameCount()` and other dynamic features | Not supported (images are still) |
| `//!SOURCE` external textures (used by RAVU, NIS, SMAA and others) | Not supported yet |
| Other directives and functions | Same |

---

## 11. Porting from mpv (also the rules of the conversion script)

| mpv | NeeView |
|---|---|
| Each `//!HOOK MAIN` pass | `//!PASS n` + `//!STYLE PS` |
| `vec4 hook()` | `float4 PassN(float2 pos)` |
| `//!BIND X` | `//!IN X` (`HOOKED`/`MAIN` → `INPUT`) |
| `//!SAVE X` | `//!OUT X`; the last pass that writes `MAIN` writes `OUTPUT` instead, earlier ones write intermediate textures |
| `//!WIDTH X.w 2 *` | The texture's `//!WIDTH`, rewritten as an expression of `INPUT_WIDTH` |
| `//!WHEN OUTPUT.w MAIN.w / 1.200 > OUTPUT.h MAIN.h / 1.200 > *` | `//!WHEN TARGET_WIDTH > INPUT_WIDTH * 1.2 && TARGET_HEIGHT > INPUT_HEIGHT * 1.2` |
| `NATIVE`, `OUTPUT` (in `WHEN` or sizes) | `SOURCE_*`, `TARGET_*` |
| `//!HOOK PREKERNEL` | `//!DEFERRED` |
| `X_tex`, `X_texOff`, `X_pos`, `X_pt`, `X_size` | Macros defined at the start of the pass block |

---

## 12. Complete example: automatic pre-downscale ×2

Anime4K's `AutoDownscalePre_x2` in this format (in mpv it needs `NATIVE`/`OUTPUT` to be expressed):

```hlsl
//!NEEVIEW EFFECT
//!VERSION 1
//!DESC Anime4K AutoDownscalePre x2
//!WHEN TARGET_WIDTH > SOURCE_WIDTH * 1.2 && TARGET_WIDTH < SOURCE_WIDTH * 2.0 && TARGET_HEIGHT > SOURCE_HEIGHT * 1.2 && TARGET_HEIGHT < SOURCE_HEIGHT * 2.0

//!TEXTURE
Texture2D INPUT;

//!TEXTURE
//!WIDTH TARGET_WIDTH
//!HEIGHT TARGET_HEIGHT
Texture2D OUTPUT;

//!SAMPLER
//!FILTER LINEAR
SamplerState sam;

//!PASS 1
//!STYLE PS
//!IN INPUT
//!OUT OUTPUT

float4 Pass1(float2 pos)
{
    return INPUT.SampleLevel(sam, pos, 0);
}
```
