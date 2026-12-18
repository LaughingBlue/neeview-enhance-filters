#!/usr/bin/env python3
"""Run an ncnn model on a PNG with the official ncnn runtime (CPU, fp32) to get reference output.

The image is fed as RGB in [0, 1] (CHW). Models with a pixel-unshuffle (Reorg) get the image padded
to a multiple of the stride by repeating the edge, and the result cropped back, the same as the
NeeView conversion does.

Run with the ncnn venv (see README.md):  .venv-ncnn\\Scripts\\python.exe -I ncnn_reference.py MODEL.param IN.png OUT.png
"""

import sys

import ncnn
import numpy as np
from PIL import Image


def io_names_and_stride(param):
    lines = [l.split() for l in open(param, encoding="ascii").read().split("\n")[2:] if l.strip()]
    first = next(l for l in lines if l[0] == "Input")
    stride = 1
    for l in lines:
        if l[0] == "Reorg":
            stride = int(next(p for p in l if p.startswith("0=")).split("=")[1])
    last = lines[-1]
    nb = int(last[2])
    return first[4], last[4 + nb], stride


def main():
    param, src, dst = sys.argv[1:4]
    in_name, out_name, stride = io_names_and_stride(param)
    net = ncnn.Net()
    net.opt.use_vulkan_compute = False
    net.opt.use_fp16_packed = False
    net.opt.use_fp16_storage = False
    net.opt.use_fp16_arithmetic = False
    net.opt.use_bf16_storage = False
    net.load_param(param)
    net.load_model(param[:-len(".param")] + ".bin")

    img = np.asarray(Image.open(src).convert("RGB"), np.float32) / 255
    h, w = img.shape[:2]
    padded = np.pad(img, ((0, (-h) % stride), (0, (-w) % stride), (0, 0)), mode="edge")
    # Keep the array alive and let ncnn copy it: a Mat made from a temporary array points at freed memory.
    chw = np.ascontiguousarray(padded.transpose(2, 0, 1))
    mat = ncnn.Mat(chw).clone()
    ex = net.create_extractor()
    ex.input(in_name, mat)
    ret, out = ex.extract(out_name)
    if ret != 0:
        print(f"extract failed: {ret}", file=sys.stderr)
        return 1
    arr = np.array(out)
    scale = arr.shape[1] // padded.shape[0]
    arr = arr[:, :h * scale, :w * scale]
    Image.fromarray(np.round(np.clip(arr.transpose(1, 2, 0), 0, 1) * 255).astype(np.uint8), "RGB").save(dst)
    print(f"{dst}: {w * scale}x{h * scale} (x{scale})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
