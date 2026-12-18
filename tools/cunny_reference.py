#!/usr/bin/env python3
"""Reference implementation of CuNNy effects (Magpie or NeeView format), in numpy.

Reads the weights straight from the .hlsl text and evaluates the network on the CPU, to check
NeeView's GPU runner independently. Only the statement forms CuNNy uses are understood; any
other statement is an error, so nothing is silently skipped.

Semantics follow D3D11: point sampling with clamp at integer offsets, R8G8B8A8_UNORM intermediates
rounded to 8 bits, bilinear sampling of INPUT for the residual, the result rounded to 8 bits.

Usage:
    python -I cunny_reference.py EFFECT.hlsl IN.png OUT.png
"""

import argparse
import re
import sys

import numpy as np
from PIL import Image

NUM = r"-?\d+(?:\.\d+)?(?:e[-+]?\d+)?"


def parse(text):
    formats = {}
    for m in re.finditer(r"//!TEXTURE\s*\n((?://!.*\n)*)\s*Texture2D\s+(\w+);", text):
        fm = re.search(r"//!FORMAT\s+(\w+)", m.group(1))
        formats[m.group(2)] = fm.group(1) if fm else None

    passes = []
    blocks = re.split(r"^//!PASS (\d+)\s*$", text, flags=re.M)
    for number, block in zip(blocks[1::2], blocks[2::2]):
        block = re.split(r"^//!(?:TEXTURE|SAMPLER|COMMON|PARAMETER)\s*$", block, flags=re.M)[0]
        macros = {}
        for m in re.finditer(r"#define (L\d+)\(x, y\) V(\d)\(O\((\w+), x, y\)(\.rgb)?\)", block):
            macros[m.group(1)] = (m.group(3), int(m.group(2)))
        body = re.search(r"void Pass\d+\(uint2 blockStart, uint3 tid\) \{\n(.*?)\n\}", block, re.S)
        if not body:
            raise ValueError(f"pass {number}: no CS entry point")
        passes.append((int(number), macros, body.group(1)))
    return formats, passes


def shift(tex, dx, dy):
    """Point sample at integer offsets with clamp addressing."""
    h, w = tex.shape[:2]
    ys = np.clip(np.arange(h) + dy, 0, h - 1)
    xs = np.clip(np.arange(w) + dx, 0, w - 1)
    return tex[ys][:, xs]


def bilinear_x2(img):
    """INPUT sampled bilinearly at the centres of a 2x output grid (clamp)."""
    def axis(a, n, ax):
        u = (np.arange(2 * n) + 0.5) / 2 - 0.5
        i0 = np.floor(u).astype(int)
        f = u - i0
        a0 = np.take(a, np.clip(i0, 0, n - 1), axis=ax)
        a1 = np.take(a, np.clip(i0 + 1, 0, n - 1), axis=ax)
        shape = [1] * a.ndim
        shape[ax] = -1
        f = f.reshape(shape)
        return a0 * (1 - f) + a1 * f
    h, w = img.shape[:2]
    return axis(axis(img, h, 0), w, 1)


def store(value, fmt):
    if fmt is None or fmt == "R16G16B16A16_FLOAT":
        return value.astype(np.float16).astype(np.float64)
    if fmt == "R8G8B8A8_UNORM":
        return np.round(np.clip(value, 0, 1) * 255) / 255
    if fmt == "R32G32B32A32_FLOAT":
        return value.astype(np.float32).astype(np.float64)
    raise ValueError(f"format {fmt} not handled")


def run(text, image):
    formats, passes = parse(text)
    h, w = image.shape[:2]
    tex = {"INPUT": image}
    output = None
    swizzle = {"x": 0, "y": 1, "z": 2, "w": 3}

    for number, macros, body in passes:
        regs, samples, writes = {}, {}, []
        statements = [s.strip() for s in body.replace("\n", " ").split(";")]
        for s in statements:
            if not s or s.startswith(("float2 pt", "uint2 gxy", "uint2 sz", "if (", "float2 pos", "return")):
                continue
            if m := re.fullmatch(r"V[34] (s\d+_\d+_\d+(?:, s\d+_\d+_\d+)*)", s):
                continue
            if m := re.fullmatch(r"V4 ((?:r\d+ = 0\.0(?:, )?)+)", s):
                for name in re.findall(r"r\d+", m.group(1)):
                    regs[name] = np.zeros((h, w, 4))
                continue
            if m := re.fullmatch(rf"(r\d+) = V4\(({NUM}), ({NUM}), ({NUM}), ({NUM})\)", s):
                regs[m.group(1)] = np.broadcast_to(np.array([float(m.group(i)) for i in range(2, 6)]), (h, w, 4)).copy()
                continue
            if m := re.fullmatch(rf"(s\d+_\d+_\d+) = (L\d+)\(({NUM}), ({NUM})\)", s):
                source, n = macros[m.group(2)]
                samples[m.group(1)] = shift(tex[source], int(float(m.group(3))), int(float(m.group(4))))[..., :n]
                continue
            if m := re.fullmatch(r"(r\d+) = MulAdd\((s\d+_\d+_\d+), (M4|M3x4)\(([^)]*)\), (r\d+)\)", s):
                values = np.array([float(v) for v in m.group(4).split(",")])
                rows = 4 if m.group(3) == "M4" else 3
                regs[m.group(1)] = samples[m.group(2)] @ values.reshape(rows, 4) + regs[m.group(5)]
                continue
            if m := re.fullmatch(r"(r\d+) = max\((r\d+), 0\.0\)", s):
                regs[m.group(1)] = np.maximum(regs[m.group(2)], 0.0)
                continue
            if m := re.fullmatch(r"(T\d+)\[gxy\] = (r\d+)", s):
                writes.append((m.group(1), store(regs[m.group(2)], formats.get(m.group(1)))))
                continue
            if s.startswith("float2 opt"):
                if output is None:
                    output = np.zeros((2 * h, 2 * w, 3))
                    upscaled = bilinear_x2(image[..., :3])
                continue
            if m := re.fullmatch(r"OUTPUT\[gxy \+ int2\((\d), (\d)\)\] = MF4\(saturate\(INPUT\.SampleLevel\(SL, fpos \+ float2\("
                                 rf"({NUM}), ({NUM})\) \* opt, 0\)\.rgb \+ MF3\((r\d+)\.(\w), (r\d+)\.(\w), (r\d+)\.(\w)\)\), 1\.0\)", s):
                ox, oy = int(m.group(1)), int(m.group(2))
                if (float(m.group(3)), float(m.group(4))) != (ox, oy):
                    raise ValueError(f"pass {number}: sample offset differs from the write offset")
                residual = np.stack([regs[m.group(5 + 2 * c)][..., swizzle[m.group(6 + 2 * c)]] for c in range(3)], axis=-1)
                output[oy::2, ox::2] = np.clip(upscaled[oy::2, ox::2] + residual, 0, 1)
                continue
            raise ValueError(f"pass {number}: statement not understood: {s[:120]}")
        for name, value in writes:
            tex[name] = value
        print(f"pass {number}: {len(statements)} statements")

    if output is None:
        raise ValueError("no pass writes OUTPUT")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("effect")
    parser.add_argument("input")
    parser.add_argument("output")
    args = parser.parse_args()

    with open(args.effect, encoding="utf-8-sig") as f:
        text = f.read().replace("\r\n", "\n")
    image = np.asarray(Image.open(args.input).convert("RGBA")).astype(np.float64) / 255
    try:
        result = run(text, image)
    except ValueError as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 1
    Image.fromarray(np.round(result * 255).astype(np.uint8), "RGB").save(args.output)
    print(f"{args.output}: {result.shape[1]}x{result.shape[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
