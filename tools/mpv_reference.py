#!/usr/bin/env python3
"""Render reference images with mpv (FFmpeg vf_libplacebo) and the original GLSL shaders.

For every image writes <out>/<A+B+...>/<image>@x<scale>.png, rendered at `scale` x the
input size with the shader chain A, B, ... mpv runs headless (vo=image), so no window opens.

Settings that would add processing outside the shaders are disabled: dithering, debanding,
sigmoid/linear scaling, and libplacebo's own scaler is bilinear (identity at 1:1).
The input is fed through `loop` because vf_libplacebo emits nothing for a lone still frame.

Usage:
    python -I mpv_reference.py --mpv MPV.com --out OUT_DIR --scale 2 --shader A.glsl [--shader B.glsl ...] IMG.png [...]
Several --shader options are applied in the given order (a chain), output named after the last.
"""

import argparse
import shutil
from fractions import Fraction
import subprocess
import sys
import tempfile
from pathlib import Path


def render(mpv, shaders, image, scale, out_png):
    with tempfile.TemporaryDirectory(prefix="mpvref_") as tmp:
        tmp = Path(tmp)
        # Relative shader paths avoid escaping the drive-letter colon inside the filter graph.
        names = []
        for i, shader in enumerate(shaders):
            name = f"s{i}.glsl"
            shutil.copyfile(shader, tmp / name)
            names.append(name)
        frames = tmp / "frames"
        frames.mkdir()
        if scale == 1:
            size = "w=iw:h=ih"
        elif scale.denominator == 1:
            size = f"w=iw*{scale.numerator}:h=ih*{scale.numerator}"
        else:
            size = f"w=iw*{scale.numerator}/{scale.denominator}:h=ih*{scale.numerator}/{scale.denominator}"
        shader_opts = "".join(f":custom_shader_path={n}" for n in names) if len(names) == 1 else None
        if shader_opts is None:
            # vf_libplacebo accepts only one custom shader file; concatenate the chain.
            chain = tmp / "chain.glsl"
            chain.write_text("\n".join((tmp / n).read_text(encoding="utf-8") for n in names), encoding="utf-8")
            shader_opts = ":custom_shader_path=chain.glsl"
        vf = (f"lavfi=[loop=loop=2:size=1,libplacebo={size}{shader_opts}"
              ":dithering=none:deband=0:sigmoid=0:upscaler=bilinear:downscaler=bilinear:format=rgb24]")
        cmd = [str(mpv), "--no-config", "--msg-level=all=error", "--image-display-duration=1",
               "--vo=image", "--vo-image-format=png", f"--vo-image-outdir={frames}",
               f"--vf={vf}", str(Path(image).resolve())]
        result = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True)
        first = frames / "00000001.png"
        if result.returncode != 0 or not first.exists():
            raise RuntimeError(f"mpv failed ({result.returncode}): {result.stdout}{result.stderr}")
        out_png.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(first, out_png)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mpv", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--scale", type=Fraction, default=Fraction(2), help="e.g. 2 or 3/2")
    parser.add_argument("--shader", required=True, action="append", type=Path)
    parser.add_argument("images", nargs="+", type=Path)
    args = parser.parse_args()

    # A chain is stored as "A+B+C"; the file name carries the scale so one chain can have several.
    target = args.out / "+".join(s.stem for s in args.shader)
    for image in args.images:
        scale_tag = str(args.scale) if args.scale.denominator == 1 else f"{float(args.scale):g}"
        out_png = target / f"{image.stem}@x{scale_tag}.png"
        render(args.mpv, args.shader, image, args.scale, out_png)
        print(f"wrote {out_png}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
