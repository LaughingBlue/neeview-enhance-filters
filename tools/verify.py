#!/usr/bin/env python3
"""Verify NeeView effects against mpv references.

For every <reference>/mpv/<A+B+...>/<image>@x<scale>.png, runs the chain A, B, ... with srcli
(NeeView.EnhanceFilters) on <reference>/input/<image>.png at the same output size and compares.
Chain items are effect file names, resolved in the --effects folders.

Usage:
    python -I verify.py --effects DIR [--effects DIR ...] --reference DIR [--cache DIR] [--max-diff 2] [--warp]
"""

import argparse
import subprocess
import sys
from pathlib import Path

from PIL import Image

TOOLS = Path(__file__).resolve().parent
SRCLI = TOOLS / "srcli" / "bin" / "Release" / "net10.0-windows" / "srcli.exe"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--effects", required=True, action="append", type=Path)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--max-diff", type=int, default=2)
    parser.add_argument("--warp", action="store_true")
    args = parser.parse_args()

    out_root = args.reference / ("ours-warp" if args.warp else "ours")
    failures = total = 0
    for ref_dir in sorted(p for p in (args.reference / "mpv").iterdir() if p.is_dir()):
        chain = ref_dir.name.split("+")
        for ref in sorted(ref_dir.glob("*.png")):
            src = args.reference / "input" / (ref.stem.split("@")[0] + ".png")
            width, height = Image.open(ref).size
            ours = out_root / ref_dir.name / ref.name
            cmd = [str(SRCLI), "run", "--size", f"{width}x{height}"]
            for folder in args.effects:
                cmd += ["--effects", str(folder)]
            if args.cache:
                cmd += ["--cache", str(args.cache)]
            if args.warp:
                cmd.append("--warp")
            cmd += ["--chain", *chain, str(src), str(ours)]
            run = subprocess.run(cmd, capture_output=True, text=True)
            total += 1
            label = f"{'+'.join(c.replace('Anime4K_', '') for c in chain):<58} {ref.name:<18}"
            if run.returncode != 0:
                failures += 1
                print(f"FAIL  {label} runner error: {run.stdout}{run.stderr}".rstrip())
                continue
            cmp = subprocess.run([sys.executable, "-I", str(TOOLS / "compare.py"), str(ref), str(ours),
                                  "--max-diff", str(args.max_diff), "--diff-image", str(ours.with_suffix(".diff.png"))],
                                 capture_output=True, text=True)
            failures += cmp.returncode != 0
            print(f"{'ok  ' if cmp.returncode == 0 else 'FAIL'}  {label} {cmp.stdout.strip()}")
    print(f"{total - failures} of {total} comparisons within max diff {args.max_diff}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
