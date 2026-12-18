#!/usr/bin/env python3
"""Generate small synthetic test images for shader verification.

These only need to exercise the shaders (edges, flat fills, gradients, fine detail);
the comparison is implementation vs. mpv, not image quality.

Usage:
    python -I make_test_images.py OUT_DIR
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


def line_art(size=(320, 240)):
    img = Image.new("RGB", size, (250, 248, 240))
    d = ImageDraw.Draw(img)
    d.ellipse((30, 30, 150, 150), fill=(240, 200, 170), outline=(20, 20, 30), width=3)
    d.polygon([(180, 40), (300, 90), (220, 200)], fill=(90, 140, 220), outline=(10, 10, 20))
    d.rectangle((40, 170, 160, 220), fill=(200, 60, 80), outline=(0, 0, 0), width=2)
    for i in range(12):
        d.line((170 + i * 12, 210, 200 + i * 9, 120), fill=(30, 30, 40), width=1)
    d.text((60, 80), "NeeView 4K", fill=(10, 10, 10))
    # Soften like a downscaled anime frame so the restore/upscale nets have something to do.
    return img.filter(ImageFilter.GaussianBlur(0.7))


def gradients(size=(256, 192)):
    w, h = size
    img = Image.new("RGB", size)
    px = img.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = (x * 255 // (w - 1), y * 255 // (h - 1), ((x ^ y) & 0x3F) * 4)
    return img


def checker(size=(200, 150), cell=5):
    img = Image.new("RGB", size)
    d = ImageDraw.Draw(img)
    for y in range(0, size[1], cell):
        for x in range(0, size[0], cell):
            if (x // cell + y // cell) % 2:
                d.rectangle((x, y, x + cell - 1, y + cell - 1), fill=(255, 255, 255))
    return img


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for name, img in (("lineart", line_art()), ("gradients", gradients()), ("checker", checker())):
        img.save(out / f"{name}.png")
        print(f"{name}.png {img.size[0]}x{img.size[1]}")


if __name__ == "__main__":
    main()
