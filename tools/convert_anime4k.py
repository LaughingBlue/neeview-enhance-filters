#!/usr/bin/env python3
"""Convert Anime4K mpv user shaders (GLSL hook format) into NeeView effect files (FORMAT.md v1).

For every input .glsl file this writes <out>/<Name>.hlsl: one self-contained NeeView effect
with //!TEXTURE, //!SAMPLER, //!COMMON and one PS-style //!PASS block per mpv pass.

Mapping (FORMAT.md §11):
  - each `//!HOOK MAIN` pass       -> `//!PASS n` + `//!STYLE PS`, `vec4 hook()` wrapped by `float4 PassN(float2 pos)`
  - BIND HOOKED / MAIN             -> the current MAIN texture (INPUT until a pass rewrites MAIN)
  - SAVE X                         -> OUT X; a name saved twice gets a new versioned texture (X_2, ...)
  - last pass that writes MAIN     -> OUT OUTPUT; earlier MAIN writes go to versioned textures
  - `//!HOOK PREKERNEL`            -> `//!DEFERRED` (INPUT = final image of the chain, OUT OUTPUT)
  - Anime4K's upscale //!WHEN      -> `//!WHEN TARGET_WIDTH > INPUT_WIDTH * 1.2 && ...`
  - X_tex / X_texOff / X_pos / X_pt / X_size -> macros at the top of each pass block

Only the subset of the mpv hook format that Anime4K uses is supported. Anything else is a hard
error, never a guess. The comment header of the source file is copied into the output.

Usage:
    python -I convert_anime4k.py --out OUT_DIR [--notice TEXT ...] SHADER.glsl [SHADER.glsl ...]
"""

import argparse
import hashlib
import re
import sys
from fractions import Fraction
from pathlib import Path

KNOWN_DIRECTIVES = {"DESC", "HOOK", "BIND", "SAVE", "WIDTH", "HEIGHT", "COMPONENTS", "WHEN"}
KNOWN_STAGES = {"MAIN", "PREKERNEL"}
UPSCALE_WHEN = "OUTPUT.w MAIN.w / 1.200 > OUTPUT.h MAIN.h / 1.200 > *"
UPSCALE_WHEN_V1 = "TARGET_WIDTH > INPUT_WIDTH * 1.2 && TARGET_HEIGHT > INPUT_HEIGHT * 1.2"
MAX_INPUTS = 16

# GLSL tokens that have no checked translation. Hitting one means the converter must be extended.
FORBIDDEN = [
    (r"\bmat[234](x[234])?\b", "matrix outside the `mat4(<numbers>) * <operand>` pattern"),
    (r"\bmod\s*\(", "mod() (GLSL and HLSL fmod differ for negative values)"),
    (r"\b(texture|texelFetch|textureGather|textureSize|textureLod)\s*\(", "raw texture access"),
    (r"\bgl_\w+", "GLSL built-in variable"),
    (r"\b(atan|inversesqrt|mix|fract)\s*\(", "GLSL function left untranslated"),
    (r"\b(highp|mediump|lowp|precision)\b", "precision qualifier"),
    (r"\b(float|int|uint|bool|[biu]?vec[234])\s*\[", "array constructor"),
    (r"\.[stpq]{1,4}\b", "stpq swizzle"),
    (r"\b(uvec[234]|bvec[234]|dvec[234])\b", "unsupported vector type"),
]

# Names the generated code reserves.
RESERVED = {"INPUT", "OUTPUT", "sam", "__pos"}


class ConvertError(Exception):
    pass


# --------------------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------------------

def split_passes(text):
    """Split an mpv user shader into (header_lines, [raw pass]).

    A pass starts at a `//!` directive line that follows code of the previous pass.
    """
    header, passes, current = [], [], None
    for line in text.splitlines():
        m = re.match(r"^//!(\w+)\s*(.*?)\s*$", line)
        if m:
            if current is None or current["has_code"]:
                current = {"directives": [], "code": [], "has_code": False}
                passes.append(current)
            current["directives"].append((m.group(1), m.group(2)))
            continue
        if current is None:
            header.append(line)
            continue
        current["code"].append(line)
        stripped = line.strip()
        if stripped and not stripped.startswith("//"):
            current["has_code"] = True
    return header, passes


def source_header(header_lines):
    """Return the comment header that precedes the first pass, as `//` lines (blank lines kept)."""
    lines = [line.rstrip() if line.startswith("//") else "//" for line in header_lines]
    # A link a redistribution added to its copies; not part of the original header.
    lines = [line for line in lines if "hooke007/mpv_PlayKit" not in line]
    while lines and lines[0] == "//":
        lines.pop(0)
    while lines and lines[-1] == "//":
        lines.pop()
    return lines


def parse_size(expr, where):
    """Parse an mpv RPN size such as `MAIN.w` or `conv2d_tf.w 2 *` into (texture, Fraction)."""
    stack = []
    for token in expr.split():
        m = re.fullmatch(r"(\w+)\.([wh])", token)
        if m:
            if m.group(1) in ("OUTPUT", "NATIVE"):
                raise ConvertError(f"{where}: size relative to {m.group(1)} is not supported")
            stack.append(("ref", m.group(1), Fraction(1)))
        elif re.fullmatch(r"\d+(\.\d+)?", token):
            stack.append(("const", Fraction(token)))
        elif token in ("*", "/"):
            if len(stack) < 2:
                raise ConvertError(f"{where}: malformed size expression '{expr}'")
            right, left = stack.pop(), stack.pop()
            if left[0] != "ref" or right[0] != "const":
                raise ConvertError(f"{where}: unsupported size expression '{expr}'")
            stack.append(("ref", left[1], left[2] * right[1] if token == "*" else left[2] / right[1]))
        else:
            raise ConvertError(f"{where}: unsupported token '{token}' in size expression '{expr}'")
    if len(stack) != 1 or stack[0][0] != "ref":
        raise ConvertError(f"{where}: malformed size expression '{expr}'")
    return stack[0][1], stack[0][2]


def parse_pass(raw, index, name):
    where = f"{name} pass {index}"
    info = {"desc": None, "hook": None, "binds": [], "save": None,
            "width": None, "height": None, "when": None}
    for key, value in raw["directives"]:
        if key not in KNOWN_DIRECTIVES:
            raise ConvertError(f"{where}: unsupported directive //!{key}")
        if key == "DESC":
            info["desc"] = value
        elif key == "HOOK":
            if info["hook"] is not None:
                raise ConvertError(f"{where}: multiple //!HOOK")
            if value not in KNOWN_STAGES:
                raise ConvertError(f"{where}: unsupported hook stage '{value}'")
            info["hook"] = value
        elif key == "BIND":
            info["binds"].append(value)
        elif key == "SAVE":
            info["save"] = value
        elif key == "WIDTH":
            info["width"] = parse_size(value, where)
        elif key == "HEIGHT":
            info["height"] = parse_size(value, where)
        elif key == "WHEN":
            info["when"] = value
        # COMPONENTS is ignored: intermediates are always R16G16B16A16_FLOAT.
    if info["hook"] is None:
        raise ConvertError(f"{where}: missing //!HOOK")
    if not info["binds"]:
        raise ConvertError(f"{where}: no //!BIND")
    if info["when"] not in (None, UPSCALE_WHEN):
        raise ConvertError(f"{where}: unsupported //!WHEN '{info['when']}'")
    info["code"] = raw["code"]
    return info


# --------------------------------------------------------------------------------------
# GLSL -> HLSL body translation
# --------------------------------------------------------------------------------------

MAT4_PATTERN = re.compile(r"mat4\(\s*([-+0-9.eE,\s]+?)\s*\)\s*\*\s*(\w+(?:\s*\([^()]*\))?)")
CONSTRUCTOR_PATTERN = re.compile(r"\b(float|int|uint|bool)([234]?)\s*\(")


def rewrite_mat4(code, where):
    """GLSL `mat4(L) * v` (column-major) == HLSL `mul(v, float4x4(L))` (row-major), same L order."""
    count = 0

    def repl(m):
        nonlocal count
        if len(m.group(1).split(",")) != 16:
            raise ConvertError(f"{where}: mat4 without 16 values")
        count += 1
        return f"mul({m.group(2)}, float4x4({m.group(1)}))"

    return MAT4_PATTERN.sub(repl, code), count


def find_call_end(code, open_index):
    """Return (index of the matching close paren, [top-level argument strings])."""
    depth, args, start = 0, [], open_index + 1
    for i in range(open_index, len(code)):
        c = code[i]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                args.append(code[start:i])
                return i, args
        elif c == "," and depth == 1:
            args.append(code[start:i])
            start = i + 1
    raise ConvertError("unbalanced parentheses")


def rewrite_single_arg_constructors(code):
    """HLSL has no `float2(x)` splat; `T(x)` with one argument becomes the cast `((T)(x))`.

    Processed right to left so inner rewrites never shift the start of outer matches.
    """
    for m in reversed(list(CONSTRUCTOR_PATTERN.finditer(code))):
        close_index, args = find_call_end(code, m.end() - 1)
        if len(args) != 1 or not args[0].strip():
            continue
        type_name = m.group(1) + m.group(2)
        code = code[:m.start()] + f"(({type_name})({args[0].strip()}))" + code[close_index + 1:]
    return code


def translate_body(lines, where):
    code = "\n".join(lines)
    code, mat_count = rewrite_mat4(code, where)
    code = re.sub(r"\bivec([234])\b", r"int\1", code)
    code = re.sub(r"\bvec([234])\b", r"float\1", code)
    code = re.sub(r"\bfract\s*\(", "frac(", code)
    code = re.sub(r"\bmix\s*\(", "lerp(", code)
    code = rewrite_single_arg_constructors(code)

    code_only = "\n".join(line.split("//", 1)[0] for line in code.splitlines())
    for pattern, reason in FORBIDDEN:
        m = re.search(pattern, code_only)
        if m:
            raise ConvertError(f"{where}: {reason}: '{m.group(0)}'")
    for word in RESERVED:
        if re.search(rf"\b{re.escape(word)}\b", code_only):
            raise ConvertError(f"{where}: uses the reserved name '{word}'")
    return code.strip("\n"), mat_count


# --------------------------------------------------------------------------------------
# Generation
# --------------------------------------------------------------------------------------

def size_expr(axis_name, factor):
    """INPUT-relative size expression for //!WIDTH or //!HEIGHT."""
    if factor == 1:
        return axis_name
    if factor.denominator == 1:
        return f"{axis_name} * {factor.numerator}"
    return f"{axis_name} * {factor.numerator} / {factor.denominator}"


def size_hlsl(scale):
    """HLSL expression for the pixel size of a texture with INPUT-relative scale (sw, sh).

    Rounds half up like the runner does for //!WIDTH and //!HEIGHT.
    """
    sw, sh = scale
    if sw == 1 and sh == 1:
        return "float2(GetInputSize())"
    return (f"floor(float2(GetInputSize()) * float2({float(sw)!r}, {float(sh)!r}) + 0.5)")


def texture_macros(var, aliases, scale):
    out = []
    for alias in aliases:
        out.append(f"#define {alias}_tex(p) ({var}.SampleLevel(sam, (p), 0))")
        out.append(f"#define {alias}_pos (__pos)")
        if scale is not None:
            out.append(f"#define {alias}_size ({size_hlsl(scale)})")
            out.append(f"#define {alias}_pt (1.0 / {alias}_size)")
        out.append(f"#define {alias}_texOff(off) ({alias}_tex({alias}_pos + {alias}_pt * (off)))")
    return out


def convert_file(src, out_dir, notices=()):
    name = src.stem
    raw_bytes = src.read_bytes()
    header, raw_passes = split_passes(raw_bytes.decode("utf-8"))
    if not raw_passes:
        raise ConvertError(f"{name}: no passes")
    passes = [parse_pass(p, i + 1, name) for i, p in enumerate(raw_passes)]

    whens = {p["when"] for p in passes}
    if len(whens) != 1:
        raise ConvertError(f"{name}: passes disagree on //!WHEN")

    def writes_main(p):
        return p["save"] in (None, "HOOKED", "MAIN", p["hook"])

    main_writers = [i for i, p in enumerate(passes) if p["hook"] == "MAIN" and writes_main(p)]
    deferred_writers = [i for i, p in enumerate(passes) if p["hook"] == "PREKERNEL"]
    if main_writers and deferred_writers:
        raise ConvertError(f"{name}: both MAIN and PREKERNEL write the image (unsupported)")
    last_main = main_writers[-1] if main_writers else None

    current = {"MAIN": "INPUT"}                     # mpv name -> HLSL texture
    scales = {"INPUT": (Fraction(1), Fraction(1))}  # HLSL texture -> INPUT-relative size
    versions = {}                                   # mpv name -> times saved
    intermediates = []                              # HLSL textures in declaration order
    output_scale = None
    pass_blocks = []
    total_mat = 0

    for index, p in enumerate(passes):
        number = index + 1
        where = f"{name} pass {number}"
        deferred = p["hook"] == "PREKERNEL"
        stage_aliases = ["HOOKED", p["hook"]] if p["hook"] == "MAIN" else ["HOOKED", "PREKERNEL", "MAIN"]

        # Inputs: (HLSL texture, [macro aliases]).
        inputs = []
        for bind in p["binds"]:
            if bind in stage_aliases:
                var, aliases = ("INPUT" if deferred else current["MAIN"]), stage_aliases
            else:
                if bind not in current:
                    raise ConvertError(f"{where}: binds '{bind}' before it is saved")
                var, aliases = current[bind], [bind]
            existing = next((x for x in inputs if x[0] == var), None)
            if existing:
                existing[1].extend(a for a in aliases if a not in existing[1])
            else:
                inputs.append((var, list(aliases)))
        if len(inputs) > MAX_INPUTS:
            raise ConvertError(f"{where}: {len(inputs)} inputs > {MAX_INPUTS}")

        # Output size, relative to INPUT (deferred passes keep the size of the final image).
        def axis_scale(spec, axis):
            if deferred:
                return Fraction(1)
            if spec is None:
                return scales[current["MAIN"]][axis]
            ref, factor = spec
            ref_var = current["MAIN"] if ref in stage_aliases else current.get(ref)
            if ref_var is None:
                raise ConvertError(f"{where}: size refers to unknown texture '{ref}'")
            return scales[ref_var][axis] * factor

        scale = (axis_scale(p["width"], 0), axis_scale(p["height"], 1))

        # Output texture.
        if deferred or index == last_main:
            out_var = "OUTPUT"
            if output_scale not in (None, scale):
                raise ConvertError(f"{where}: OUTPUT written with two different sizes")
            output_scale = scale
        else:
            base = "MAIN" if writes_main(p) else p["save"]
            versions[base] = versions.get(base, 0) + 1
            out_var = base if versions[base] == 1 and base != "MAIN" else f"{base}_{versions[base]}"
            if out_var in RESERVED or out_var in scales:
                raise ConvertError(f"{where}: texture name '{out_var}' collides")
            intermediates.append(out_var)
            scales[out_var] = scale
        if not deferred:
            current["MAIN" if writes_main(p) else p["save"]] = out_var

        body, mat_count = translate_body(p["code"], where)
        total_mat += mat_count

        lines = [f"//!PASS {number}"]
        if p["desc"]:
            lines.append(f"//!DESC {p['desc']}")
        lines += ["//!STYLE PS", f"//!IN {', '.join(var for var, _ in inputs)}", f"//!OUT {out_var}"]
        if deferred:
            lines.append("//!DEFERRED")
        lines.append("")
        for var, aliases in inputs:
            # In a deferred pass only INPUT has a known size (the final image).
            known = scales.get(var) if (not deferred or var == "INPUT") else None
            lines += texture_macros(var, aliases, known)
        lines += ["", body, "", f"float4 Pass{number}(float2 pos)", "{", "    __pos = pos;",
                  "    return hook();", "}", ""]
        pass_blocks.append(lines)

    source_mat = len(re.findall(r"\bmat4\s*\(", raw_bytes.decode("utf-8")))
    if source_mat != total_mat:
        raise ConvertError(f"{name}: rewrote {total_mat} of {source_mat} mat4 products")
    if output_scale is None:
        output_scale = (Fraction(1), Fraction(1))  # no pass writes the image: pass-through

    out = ["//!NEEVIEW EFFECT", "//!VERSION 1", f"//!DESC {name}"]
    if next(iter(whens)) == UPSCALE_WHEN:
        out.append(f"//!WHEN {UPSCALE_WHEN_V1}")
    out += [
        "",
        f"// Converted from {src.name}",
        f"// (sha256 {hashlib.sha256(raw_bytes).hexdigest()}).",
    ]
    out += [f"// {notice}" for notice in notices]
    original = source_header(header)
    if original:
        out += ["//", "// Original file header:"] + original
    out += ["", "//!TEXTURE", "Texture2D INPUT;", "", "//!TEXTURE",
            f"//!WIDTH {size_expr('INPUT_WIDTH', output_scale[0])}",
            f"//!HEIGHT {size_expr('INPUT_HEIGHT', output_scale[1])}",
            "Texture2D OUTPUT;", ""]
    for var in intermediates:
        sw, sh = scales[var]
        out += ["//!TEXTURE", f"//!WIDTH {size_expr('INPUT_WIDTH', sw)}",
                f"//!HEIGHT {size_expr('INPUT_HEIGHT', sh)}", "//!FORMAT R16G16B16A16_FLOAT",
                f"Texture2D {var};", ""]
    out += ["//!SAMPLER", "//!FILTER LINEAR", "SamplerState sam;", "",
            "//!COMMON", "// Normalized position of the current output pixel (HOOKED_pos in the original GLSL).",
            "static float2 __pos;", ""]
    for block in pass_blocks:
        out += block

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{name}.hlsl").write_text("\n".join(out).rstrip("\n") + "\n", encoding="utf-8", newline="\n")
    return {"name": name, "passes": len(passes), "upscale": next(iter(whens)) == UPSCALE_WHEN,
            "scale": output_scale[0], "deferred": bool(deferred_writers)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True, type=Path, help="output directory")
    parser.add_argument("--notice", action="append", default=[],
                        help="comment line added after the conversion note (repeatable), e.g. origin and modification date")
    parser.add_argument("sources", nargs="+", type=Path, help="mpv .glsl shader files")
    args = parser.parse_args()

    failures = 0
    for src in args.sources:
        try:
            m = convert_file(src, args.out, args.notice)
            print(f"ok    {m['name']:<42} passes={m['passes']:>3} scale={str(m['scale']):<4} "
                  f"when={'upscale' if m['upscale'] else '-':<7} deferred={m['deferred']}")
        except ConvertError as e:
            failures += 1
            print(f"FAIL  {src.name}: {e}")
    print(f"{len(args.sources) - failures} converted, {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
