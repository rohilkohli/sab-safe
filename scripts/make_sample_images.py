"""Draw the synthetic sample photos used by the demo (no real photos, no third-party images).

Every picture is an illustration generated here with Pillow: a shop interior per merchant,
plus claim pictures derived from the baselines (fire, theft, unchanged, blurry).
Run:  python scripts/make_sample_images.py
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent.parent / "web" / "samples"
W, H = 960, 640
PALETTE = {
    "kirana": [(214, 69, 65), (236, 177, 32), (63, 140, 133), (92, 107, 192), (240, 240, 235), (186, 104, 200)],
    "sweets": [(233, 150, 60), (250, 220, 120), (200, 90, 60), (245, 200, 150), (160, 100, 60), (255, 240, 200)],
    "electronics": [(40, 44, 52), (70, 80, 100), (120, 130, 150), (30, 100, 170), (200, 200, 205), (20, 20, 24)],
    "pharmacy": [(240, 245, 245), (90, 170, 130), (60, 120, 190), (230, 235, 235), (200, 80, 80), (255, 255, 255)],
    "garments": [(190, 60, 90), (60, 90, 160), (230, 190, 70), (70, 150, 110), (240, 240, 240), (120, 60, 140)],
}
# (trade, extinguisher, gas cylinder + stove, tangled wiring, shutter/lock visible)
SPEC = {
    "sharma-general": ("kirana", True, False, False, True),
    "gupta-mithai": ("sweets", False, True, True, False),
    "raj-electronics": ("electronics", True, False, False, True),
    "jain-medical": ("pharmacy", True, False, False, False),
    "fashion-corner": ("garments", False, False, True, False),
}


def noise(img: Image.Image, amount: float, seed: int) -> Image.Image:
    rng = np.random.default_rng(seed)
    a = np.asarray(img, dtype=float) + rng.normal(0, amount, (img.size[1], img.size[0], 1))
    return Image.fromarray(np.clip(a, 0, 255).astype("uint8"))


def shelves(d: ImageDraw.ImageDraw, trade: str, rng: random.Random, filled: bool = True) -> None:
    cols = PALETTE[trade]
    for row in range(4):
        y = 70 + row * 105
        d.rectangle([40, y + 82, W - 40, y + 92], fill=(96, 74, 54))
        if not filled:
            continue
        x = 50
        while x < W - 90:
            w, h = rng.randint(28, 62), rng.randint(40, 78)
            c = rng.choice(cols)
            if trade == "garments":
                d.line([x, y + 4, x + w, y + 4], fill=(70, 70, 70), width=3)
                d.polygon([(x, y + 6), (x + w, y + 6), (x + w - 6, y + 80), (x + 6, y + 80)], fill=c)
            elif trade == "pharmacy":
                d.rectangle([x, y + 82 - h, x + w, y + 82], fill=c, outline=(120, 130, 130))
                d.rectangle([x + 4, y + 82 - h + 6, x + w - 4, y + 82 - h + 16], fill=rng.choice(cols))
            else:
                d.rectangle([x, y + 82 - h, x + w, y + 82], fill=c, outline=(40, 40, 40))
                d.line([x + 4, y + 82 - h + 8, x + w - 4, y + 82 - h + 8], fill=(255, 255, 255), width=2)
            x += w + rng.randint(4, 12)


def counter(d: ImageDraw.ImageDraw, trade: str) -> None:
    d.rectangle([0, 500, W, H], fill=(150, 130, 110))                       # floor
    d.rectangle([120, 470, W - 120, 540], fill=(110, 82, 58), outline=(60, 40, 28), width=3)   # counter
    d.rectangle([140, 440, 260, 470], fill=(30, 30, 34))                    # till
    d.rectangle([160, 445, 240, 458], fill=(120, 200, 140))
    d.rectangle([W - 260, 420, W - 180, 470], fill=(250, 250, 250), outline=(30, 30, 30), width=2)  # Soundbox-like speaker (generic)
    d.ellipse([W - 240, 432, W - 200, 456], fill=(40, 40, 40))


def extinguisher(d: ImageDraw.ImageDraw) -> None:
    d.rounded_rectangle([W - 90, 360, W - 50, 500], 10, fill=(200, 30, 30), outline=(90, 10, 10), width=3)
    d.rectangle([W - 80, 345, W - 60, 365], fill=(40, 40, 40))
    d.line([W - 60, 350, W - 30, 372], fill=(40, 40, 40), width=5)
    d.rectangle([W - 85, 410, W - 55, 440], fill=(250, 250, 250))


def gas(d: ImageDraw.ImageDraw) -> None:
    d.rounded_rectangle([40, 380, 110, 540], 18, fill=(60, 110, 170), outline=(20, 40, 80), width=3)
    d.rectangle([66, 368, 84, 384], fill=(50, 50, 50))
    d.rectangle([150, 505, 330, 525], fill=(90, 90, 95))                      # stove
    for cx in (190, 250, 305):
        d.ellipse([cx - 14, 495, cx + 14, 508], fill=(40, 40, 44))
    d.line([84, 372, 170, 500], fill=(200, 160, 40), width=5)                # hose


def wires(d: ImageDraw.ImageDraw, rng: random.Random) -> None:
    d.rectangle([430, 30, 530, 60], fill=(240, 240, 235), outline=(60, 60, 60), width=2)
    for _ in range(14):
        pts = [(rng.randint(430, 530), rng.randint(40, 60))]
        for _ in range(5):
            pts.append((pts[-1][0] + rng.randint(-80, 80), pts[-1][1] + rng.randint(25, 70)))
        d.line(pts, fill=rng.choice([(30, 30, 30), (200, 40, 40), (230, 200, 40)]), width=3)


def shutter(d: ImageDraw.ImageDraw) -> None:
    d.rectangle([W - 140, 40, W - 20, 70], fill=(110, 110, 118))
    for x in range(W - 140, W - 20, 12):
        d.line([x, 40, x, 70], fill=(80, 80, 88), width=1)
    d.ellipse([W - 90, 70, W - 70, 90], fill=(220, 200, 60), outline=(90, 80, 20), width=2)  # padlock


def shop(mid: str, seed: int) -> Image.Image:
    trade, ext, lpg, wiring, shut = SPEC[mid]
    rng = random.Random(seed)
    img = Image.new("RGB", (W, H), (226, 218, 200))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 500], fill=(226, 218, 200))
    shelves(d, trade, rng)
    counter(d, trade)
    if ext:
        extinguisher(d)
    if lpg:
        gas(d)
    if wiring:
        wires(d, rng)
    if shut:
        shutter(d)
    return noise(img, 4.0, seed).filter(ImageFilter.GaussianBlur(0.4))


def fire(base: Image.Image, seed: int) -> Image.Image:
    rng = random.Random(seed)
    a = np.asarray(base, dtype=float) * 0.38
    yy = np.linspace(0, 1, H)[:, None, None]
    a = a * (0.55 + 0.45 * yy)                                                # soot heavier at top
    img = Image.fromarray(np.clip(a, 0, 255).astype("uint8"))
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(9):
        cx, cy = rng.randint(120, W - 120), rng.randint(380, 520)
        for k, col in enumerate([(255, 90, 20, 200), (255, 170, 30, 210), (255, 235, 120, 220)]):
            s = 1 - k * 0.3
            d.polygon([(cx - 40 * s, cy), (cx - 18 * s, cy - 70 * s), (cx, cy - 25 * s), (cx + 20 * s, cy - 110 * s),
                       (cx + 42 * s, cy)], fill=col)
    for _ in range(40):
        x, y = rng.randint(0, W), rng.randint(0, 300)
        d.ellipse([x, y, x + rng.randint(30, 120), y + rng.randint(20, 70)], fill=(10, 10, 10, 90))
    return noise(img, 6.0, seed + 1).filter(ImageFilter.GaussianBlur(0.6))


def theft(mid: str, seed: int) -> Image.Image:
    trade = SPEC[mid][0]
    rng = random.Random(seed + 5)
    img = Image.new("RGB", (W, H), (226, 218, 200))
    d = ImageDraw.Draw(img)
    shelves(d, trade, random.Random(seed), filled=True)
    # Wipe most shelf contents back to the wall colour, leaving a few stragglers
    for row in range(4):
        y = 70 + row * 105
        d.rectangle([45, y - 2, W - 45, y + 80], fill=(226, 218, 200))
        for _ in range(3):
            x = rng.randint(60, W - 120)
            d.rectangle([x, y + 50, x + rng.randint(25, 45), y + 82], fill=rng.choice(PALETTE[trade]), outline=(40, 40, 40))
    counter(d, trade)
    trade_, ext, lpg, wiring, shut = SPEC[mid]
    if ext:
        extinguisher(d)
    if lpg:
        gas(d)
    if wiring:
        wires(d, rng)
    for _ in range(7):                                                         # boxes dumped on the floor
        x, y = rng.randint(80, W - 140), rng.randint(545, 610)
        d.rectangle([x, y, x + rng.randint(30, 60), y + rng.randint(20, 34)], fill=rng.choice(PALETTE[trade]), outline=(40, 40, 40))
    return noise(img, 4.0, seed + 9).filter(ImageFilter.GaussianBlur(0.4))


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    bases = {mid: shop(mid, 100 + i) for i, mid in enumerate(SPEC)}
    for i, (mid, im) in enumerate(bases.items()):
        im.save(OUT / f"{mid}_baseline.jpg", quality=90)
        fire(im, 1 + i).save(OUT / f"{mid}_fire.jpg", quality=90)
        theft(mid, 100 + i).save(OUT / f"{mid}_theft.jpg", quality=90)
        # Same shop, nothing wrong: re-shot with a tiny shift and noise, i.e. a different file of an undamaged shop
        unchanged = im.transform(im.size, Image.AFFINE, (1, 0, 3, 0, 1, 2))
        noise(unchanged, 5.0, 77 + i).save(OUT / f"{mid}_unchanged.jpg", quality=88)
    blurry = fire(bases["sharma-general"], 3).filter(ImageFilter.GaussianBlur(9)).point(lambda v: int(v * 0.35))
    blurry.save(OUT / "blurry_claim.jpg", quality=80)
    print("wrote", len(list(OUT.glob("*.jpg"))), "images to", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
