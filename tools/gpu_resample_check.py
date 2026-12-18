#!/usr/bin/env python3
"""Verify the GPU_Nearest / GPU_Bilinear / GPU_Bicubic / GPU_Lanczos filters against a numpy reference.

For every case the filter is run through srcli and compared with a float64 numpy implementation of
the specification (the intermediate texture is rounded to float16 between the two passes, like the
GPU does). A case passes when the largest per-channel difference is at most 1 (8-bit units).

It also prints, without judging them, an anti-aliasing check (PSNR against 4x4 block averages for a
zone plate shrunk to 1/4, with the kernel widened and with a fixed-width kernel) and timings.

Usage:
    python -I tools\\gpu_resample_check.py [--out DIR]

The default output folder is reference\\gpu-resample (test images and results). The exit code is 1
when any case fails.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRCLI = ROOT / "tools" / "srcli" / "bin" / "Release" / "net10.0-windows" / "srcli.exe"
EFFECTS = ROOT / "original-filters" / "ported"
INPUT_DIR = ROOT / "reference" / "input"

MAX_TAPS_RADIUS = 64.0  # the kernel never reaches further than +-64 input pixels


# ---------------------------------------------------------------- reference implementation

def srgb_to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((np.maximum(c, 0) + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(l):
    return np.where(l <= 0.0031308, l * 12.92, 1.055 * np.maximum(l, 0) ** (1 / 2.4) - 0.055)


def kernel_bilinear(x):
    return np.maximum(0.0, 1.0 - np.abs(x))


def make_bicubic(b, c):
    def kernel(x):
        ax = np.abs(x)
        near = ((12 - 9 * b - 6 * c) * ax ** 3 + (-18 + 12 * b + 6 * c) * ax ** 2 + (6 - 2 * b)) / 6
        far = ((-b - 6 * c) * ax ** 3 + (6 * b + 30 * c) * ax ** 2 + (-12 * b - 48 * c) * ax + (8 * b + 24 * c)) / 6
        return np.where(ax < 1, near, np.where(ax < 2, far, 0.0))
    return kernel


def make_lanczos(a):
    def kernel(x):
        ax = np.abs(x)
        safe = np.where(ax == 0, 1.0, ax)
        value = a * np.sin(np.pi * safe) * np.sin(np.pi * safe / a) / (np.pi ** 2 * safe ** 2)
        return np.where(ax == 0, 1.0, np.where(ax < a, value, 0.0))
    return kernel


def kernel_of(name, params):
    """Returns (radius, kernel function, anti-ringing amount)."""
    if name == "GPU_Bilinear":
        return 1, kernel_bilinear, 0.0
    if name == "GPU_Bicubic":
        return 2, make_bicubic(params.get("paramB", 0.0), params.get("paramC", 0.5)), 0.0
    if name == "GPU_Lanczos":
        lobes = int(params.get("lobes", 3))
        return lobes, make_lanczos(lobes), float(params.get("antiRinging", 0.0))
    raise ValueError(name)


def resample_axis(data, axis, out_n, radius, kernel, anti_ringing, fixed_width=False):
    """Resamples one axis of an (H, W, 3) float64 array following the specification."""
    in_n = data.shape[axis]
    if in_n == out_n:
        return data
    d = np.moveaxis(data, axis, 0)
    o = np.arange(out_n)
    c = (o + 0.5) * in_n / out_n - 0.5
    fs = 1.0 if fixed_width else min(max(in_n / out_n, 1.0), MAX_TAPS_RADIUS / radius)
    span = radius * fs

    matrix = np.zeros((out_n, in_n))
    for i in range(out_n):
        taps = np.arange(int(np.ceil(c[i] - span)), int(np.floor(c[i] + span)) + 1)
        w = kernel((taps - c[i]) / fs)
        np.add.at(matrix[i], np.clip(taps, 0, in_n - 1), w / w.sum())
    v = np.tensordot(matrix, d, axes=(1, 0))

    if anti_ringing > 0 and out_n > in_n:
        i0 = np.floor(c).astype(int)
        a = d[np.clip(i0, 0, in_n - 1)]
        b = d[np.clip(i0 + 1, 0, in_n - 1)]
        v = v + anti_ringing * (np.clip(v, np.minimum(a, b), np.maximum(a, b)) - v)
    return np.moveaxis(v, 0, axis)


def reference(img8, out_w, out_h, name, params, fixed_width=False):
    """img8: (H, W, 3) uint8. Returns the expected (out_h, out_w, 3) uint8 image."""
    in_h, in_w = img8.shape[:2]
    if name == "GPU_Nearest":
        xs = np.minimum(((2 * np.arange(out_w) + 1) * in_w) // (2 * out_w), in_w - 1)
        ys = np.minimum(((2 * np.arange(out_h) + 1) * in_h) // (2 * out_h), in_h - 1)
        return img8[ys][:, xs]

    radius, kernel, anti_ringing = kernel_of(name, params)
    linear = int(params.get("linearLight", 1)) != 0
    x = img8.astype(np.float64) / 255.0
    if linear:
        x = srgb_to_linear(x)
    x = resample_axis(x, 1, out_w, radius, kernel, anti_ringing, fixed_width)
    x = x.astype(np.float16).astype(np.float64)  # the intermediate texture
    x = resample_axis(x, 0, out_h, radius, kernel, anti_ringing, fixed_width)
    if linear:
        x = linear_to_srgb(np.maximum(x, 0))
    return np.rint(np.clip(x, 0, 1) * 255).astype(np.uint8)


# ---------------------------------------------------------------- test images

def make_noise(width, height, seed):
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, size=(height, width, 3), dtype=np.uint8)


def make_zone_plate(size):
    y, x = np.mgrid[0:size, 0:size].astype(np.float64)
    r2 = (x - size / 2 + 0.5) ** 2 + (y - size / 2 + 0.5) ** 2
    r_max = size / 2 * np.sqrt(2)
    phase = np.pi * r2 / (2 * r_max)  # local frequency reaches 0.5 cycles/pixel at the corners
    channels = [0.5 + 0.5 * np.cos(phase + offset) for offset in (0.0, 2.0944, 4.18879)]
    return np.rint(np.stack(channels, axis=2) * 255).astype(np.uint8)


def save(path, img8):
    Image.fromarray(img8).save(path)


def load(path):
    return np.asarray(Image.open(path).convert("RGB"))


# ---------------------------------------------------------------- srcli

def run_srcli(name, size, params, src, dst):
    """Runs one filter; returns (ok, run_ms or message)."""
    cmd = [str(SRCLI), "run", "--effects", str(EFFECTS), "--chain", name, "--size", f"{size[0]}x{size[1]}"]
    for key, value in params.items():
        cmd += ["--param", f"{key}={value}"]
    cmd += [str(src), str(dst)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return False, (result.stderr.strip() or result.stdout.strip())[:200]
    match = re.search(r"run (\d+) ms", result.stdout)
    return True, int(match.group(1)) if match else -1


def psnr(a, b):
    mse = float(np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2))
    return float("inf") if mse == 0 else 10 * np.log10(255.0 ** 2 / mse)


# ---------------------------------------------------------------- cases

def scaled(size, fx, fy=None):
    fy = fx if fy is None else fy
    return (max(1, round(size[0] * fx)), max(1, round(size[1] * fy)))


def build_cases(images):
    """Returns a list of (filter name, params, input name, output size)."""
    cases = []
    n64, n97 = images["noise64x48"], images["noise97x61"]

    def sizes(img, extra=()):
        h, w = img.shape[:2]
        base = (w, h)
        result = [scaled(base, f) for f in (1.5, 2, 3.7, 0.5, 0.3, 0.1)]
        result.append(scaled(base, 2, 0.5))
        result.extend(extra)
        return result

    # Default parameters over the whole size matrix.
    for name in ("GPU_Nearest", "GPU_Bilinear", "GPU_Bicubic", "GPU_Lanczos"):
        for size in sizes(n64):
            cases.append((name, {}, "noise64x48", size))
        for size in ((194, 122), (29, 18), (97, 120), (97, 30), (200, 61), (30, 61)):
            cases.append((name, {}, "noise97x61", size))

    # Parameter variations (enlarging and shrinking).
    for b, c in ((0, 0.5), (1 / 3, 1 / 3), (0, 0), (1, 0)):
        for size in (scaled((64, 48), 2.7), scaled((64, 48), 0.3), (128, 24)):
            cases.append(("GPU_Bicubic", {"paramB": b, "paramC": c}, "noise64x48", size))
    for lobes in (2, 3, 4):
        for ar in (0, 1):
            for size in (scaled((64, 48), 2.7), scaled((64, 48), 0.3)):
                cases.append(("GPU_Lanczos", {"lobes": lobes, "antiRinging": ar}, "noise64x48", size))
    cases.append(("GPU_Lanczos", {"lobes": 3, "antiRinging": 0.5}, "lineart", scaled((320, 240), 2)))
    cases.append(("GPU_Lanczos", {"lobes": 2, "antiRinging": 1}, "noise97x61", (97, 120)))
    for name in ("GPU_Bilinear", "GPU_Bicubic", "GPU_Lanczos"):
        for size in (scaled((64, 48), 2.7), scaled((64, 48), 0.3), (128, 24)):
            cases.append((name, {"linearLight": 0}, "noise64x48", size))

    # Shrinking beyond the +-64 pixel limit of the kernel footprint.
    for name, params in (("GPU_Lanczos", {"lobes": 3}), ("GPU_Lanczos", {"lobes": 4}),
                         ("GPU_Bicubic", {}), ("GPU_Bilinear", {})):
        cases.append((name, params, "zoneplate512", (16, 16)))
        cases.append((name, params, "zoneplate512", (7, 300)))

    # Natural-looking images.
    cases.append(("GPU_Lanczos", {}, "lineart", (640, 480)))
    cases.append(("GPU_Lanczos", {}, "lineart", (110, 83)))
    cases.append(("GPU_Bicubic", {"paramB": 1 / 3, "paramC": 1 / 3}, "gradients", (400, 300)))
    cases.append(("GPU_Bicubic", {}, "gradients", (97, 71)))
    cases.append(("GPU_Bilinear", {}, "checker", (301, 223)))
    cases.append(("GPU_Bilinear", {}, "checker", (77, 41)))
    cases.append(("GPU_Nearest", {}, "checker", (301, 223)))
    cases.append(("GPU_Nearest", {}, "lineart", (110, 83)))
    return cases


def format_params(params):
    return " ".join(f"{k}={v:.3g}" for k, v in params.items()) or "-"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=str(ROOT / "reference" / "gpu-resample"), help="output folder")
    args = parser.parse_args()

    out = Path(args.out)
    (out / "cases").mkdir(parents=True, exist_ok=True)
    if not SRCLI.exists():
        print(f"srcli not found: {SRCLI}")
        return 1

    # Test images.
    images = {
        "noise64x48": make_noise(64, 48, 1),
        "noise97x61": make_noise(97, 61, 2),
        "zoneplate512": make_zone_plate(512),
    }
    for name in ("lineart", "gradients", "checker"):
        images[name] = load(INPUT_DIR / f"{name}.png")
    paths = {}
    for name, img in images.items():
        paths[name] = out / f"{name}.png"
        save(paths[name], img)
    save(out / "noise3840x2160.png", make_noise(3840, 2160, 3))
    save(out / "noise1920x1080.png", make_noise(1920, 1080, 4))

    # Case comparison.
    cases = build_cases(images)
    ok_count = fail_count = 0
    print(f"{'filter':<13}{'params':<34}{'input -> output':<22}{'max':>4}{'diff1 %':>9}  result")
    for index, (name, params, source, size) in enumerate(cases):
        img = images[source]
        h, w = img.shape[:2]
        label = f"{w}x{h} -> {size[0]}x{size[1]}"
        dst = out / "cases" / f"{index:03d}_{name}.png"
        ok, info = run_srcli(name, size, params, paths[source], dst)
        if not ok:
            print(f"{name:<13}{format_params(params):<34}{label:<22}{'':>4}{'':>9}  FAIL (srcli: {info})")
            fail_count += 1
            continue
        expected = reference(img, size[0], size[1], name, params)
        actual = load(dst)
        if actual.shape != expected.shape:
            print(f"{name:<13}{format_params(params):<34}{label:<22}{'':>4}{'':>9}  FAIL (size {actual.shape[1]}x{actual.shape[0]})")
            fail_count += 1
            continue
        diff = np.abs(actual.astype(np.int32) - expected.astype(np.int32))
        max_diff = int(diff.max())
        ones = float(np.mean(diff.max(axis=2) == 1)) * 100
        passed = max_diff <= 1
        ok_count += passed
        fail_count += not passed
        print(f"{name:<13}{format_params(params):<34}{label:<22}{max_diff:>4}{ones:>9.3f}  {'OK' if passed else 'FAIL'}")

    # Unchanged size: the filter must not run, so the output equals the input.
    for name in ("GPU_Nearest", "GPU_Bilinear", "GPU_Bicubic", "GPU_Lanczos"):
        img = images["noise97x61"]
        dst = out / "cases" / f"same_{name}.png"
        ok, info = run_srcli(name, (97, 61), {}, paths["noise97x61"], dst)
        same = ok and np.array_equal(load(dst), img)
        ok_count += same
        fail_count += not same
        print(f"{name:<13}{'-':<34}{'97x61 -> 97x61':<22}{'':>4}{'':>9}  {'OK' if same else 'FAIL'} (unchanged size)")

    # Anti-aliasing evidence (printed only).
    print("\nAnti-aliasing: zone plate 512x512 -> 128x128, PSNR against the 4x4 block average (dB)")
    zone = images["zoneplate512"]
    linear = srgb_to_linear(zone.astype(np.float64) / 255.0)
    blocks = linear.reshape(128, 4, 128, 4, 3).mean(axis=(1, 3))
    average = np.rint(np.clip(linear_to_srgb(blocks), 0, 1) * 255).astype(np.uint8)
    save(out / "zoneplate128_block_average.png", average)
    gpu = out / "zoneplate128_GPU_Lanczos.png"
    ok, info = run_srcli("GPU_Lanczos", (128, 128), {}, paths["zoneplate512"], gpu)
    fixed = reference(zone, 128, 128, "GPU_Lanczos", {}, fixed_width=True)
    save(out / "zoneplate128_Lanczos_fixed_kernel.png", fixed)
    if ok:
        print(f"  GPU_Lanczos (kernel widened by the scale ratio)  : {psnr(load(gpu), average):6.2f}")
    else:
        print(f"  GPU_Lanczos failed: {info}")
    print(f"  Lanczos with a fixed width kernel (fs = 1)       : {psnr(fixed, average):6.2f}")

    # Timing (printed only).
    print("\nTiming: srcli run time (ms), default parameters")
    print(f"{'filter':<13}{'3840x2160 -> 1920x1080':>26}{'1920x1080 -> 3840x2160':>26}")
    for name in ("GPU_Nearest", "GPU_Bilinear", "GPU_Bicubic", "GPU_Lanczos"):
        times = []
        for source, size in (("noise3840x2160", (1920, 1080)), ("noise1920x1080", (3840, 2160))):
            ok, info = run_srcli(name, size, {}, out / f"{source}.png", out / "cases" / f"time_{name}.png")
            times.append(str(info) if ok else "error")
        print(f"{name:<13}{times[0]:>26}{times[1]:>26}")

    print(f"\n{ok_count} OK, {fail_count} FAIL")
    return 1 if fail_count else 0


if __name__ == "__main__":
    sys.exit(main())
