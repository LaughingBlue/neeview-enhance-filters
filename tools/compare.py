#!/usr/bin/env python3
"""Compare two RGB images pixel by pixel.

Prints max/mean absolute difference (8-bit units), PSNR and the share of pixels that differ
by more than a tolerance. Exit code 1 when the images differ in size or exceed --max-diff.

Usage:
    python -I compare.py A.png B.png [--max-diff N] [--diff-image OUT.png]
"""

import argparse
import sys

import numpy as np
from PIL import Image


def load(path):
    return np.asarray(Image.open(path).convert("RGB")).astype(np.int32)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("a")
    parser.add_argument("b")
    parser.add_argument("--max-diff", type=int, default=None, help="fail if any channel differs by more")
    parser.add_argument("--tolerance", type=int, default=1, help="per-channel difference counted as equal")
    parser.add_argument("--diff-image", help="write |A-B| amplified x16 to this file")
    args = parser.parse_args()

    a, b = load(args.a), load(args.b)
    if a.shape != b.shape:
        print(f"size mismatch: {a.shape[1]}x{a.shape[0]} vs {b.shape[1]}x{b.shape[0]}")
        return 1

    diff = np.abs(a - b)
    mse = float(np.mean(diff.astype(np.float64) ** 2))
    psnr = float("inf") if mse == 0 else 10 * np.log10(255.0 ** 2 / mse)
    over = float(np.mean(diff.max(axis=2) > args.tolerance)) * 100
    print(f"{a.shape[1]}x{a.shape[0]}  max={diff.max()}  mean={diff.mean():.4f}  "
          f"psnr={psnr:.2f}dB  pixels>{args.tolerance}: {over:.3f}%")

    if args.diff_image:
        Image.fromarray(np.clip(diff * 16, 0, 255).astype(np.uint8)).save(args.diff_image)

    if args.max_diff is not None and diff.max() > args.max_diff:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
