"""Classical (non-ML) image signals used for claims triage and the offline photo path.

Deterministic, cheap and explainable: perceptual hash, structural correlation, EXIF presence,
brightness/soot and an edge-density clutter proxy. These are screening signals, not proof.
"""
from __future__ import annotations

import io
import warnings

import numpy as np
from PIL import ExifTags, Image, ImageOps

MAX_SIDE = 1600
MAX_PIXELS = 25_000_000                      # a 12000x12000 PNG is a few KB on the wire but ~800 MB decoded
Image.MAX_IMAGE_PIXELS = MAX_PIXELS
warnings.simplefilter("error", Image.DecompressionBombWarning)
ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP")


def load(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data), formats=ALLOWED_FORMATS)
    if img.width * img.height > MAX_PIXELS:
        raise ValueError("image too large")
    img = ImageOps.exif_transpose(img).convert("RGB")
    if max(img.size) > MAX_SIDE:
        img.thumbnail((MAX_SIDE, MAX_SIDE))
    return img


def gray(img: Image.Image, n: int = 64) -> np.ndarray:
    return np.asarray(ImageOps.grayscale(img).resize((n, n), Image.BILINEAR), dtype=float)


def dhash(img: Image.Image, size: int = 8) -> int:
    g = np.asarray(ImageOps.grayscale(img).resize((size + 1, size), Image.BILINEAR), dtype=float)
    bits = (g[:, 1:] > g[:, :-1]).flatten()
    return int("".join("1" if b else "0" for b in bits), 2)


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def ncc(a: Image.Image, b: Image.Image) -> float:
    """Normalised cross-correlation of 64x64 grayscale thumbnails, in [-1, 1]."""
    x, y = gray(a), gray(b)
    x, y = x - x.mean(), y - y.mean()
    d = float(np.sqrt((x * x).sum() * (y * y).sum()))
    return float((x * y).sum() / d) if d > 0 else 0.0


def mean_brightness(img: Image.Image) -> float:
    return float(np.asarray(ImageOps.grayscale(img), dtype=float).mean())


def dark_fraction(img: Image.Image, thr: int = 55) -> float:
    return float((np.asarray(ImageOps.grayscale(img), dtype=float) < thr).mean())


def sharpness(img: Image.Image) -> float:
    g = gray(img, 128)
    lap = g[1:-1, 1:-1] * 4 - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
    return float(lap.var())


def edge_density(img: Image.Image) -> float:
    g = gray(img, 128)
    gx, gy = np.abs(np.diff(g, axis=1))[:-1, :], np.abs(np.diff(g, axis=0))[:, :-1]
    return float(((gx + gy) > 40).mean())


def clutter_proxy(img: Image.Image) -> float:
    """0 (tidy) .. 1 (busy). Edge density rescaled; a crude proxy, labelled as such in the UI."""
    return float(min(1.0, max(0.0, (edge_density(img) - 0.10) / 0.20)))


def exif_info(data: bytes) -> dict:
    try:
        img = Image.open(io.BytesIO(data))
        raw = img.getexif()
    except Exception:  # noqa: BLE001 - any decode problem means "no usable EXIF"
        return {"has_exif": False, "datetime": None, "software": None}
    tags = {ExifTags.TAGS.get(k, k): v for k, v in raw.items()}
    dt = tags.get("DateTime")
    try:
        dt = dt or {ExifTags.TAGS.get(k, k): v for k, v in raw.get_ifd(0x8769).items()}.get("DateTimeOriginal")
    except Exception:  # noqa: BLE001
        pass
    return {"has_exif": bool(tags), "datetime": str(dt) if dt else None, "software": str(tags["Software"]) if "Software" in tags else None}


def quality(img: Image.Image) -> dict:
    b, s = mean_brightness(img), sharpness(img)
    return {"brightness": round(b, 1), "sharpness": round(s, 1), "ok": 35 <= b <= 235 and s >= 25}


def sanitize_for_vlm(data: bytes) -> tuple[bytes, str]:
    """Re-encode an uploaded image to a fresh metadata-stripped RGB JPEG before sending to a VLM."""
    img = load(data)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return buf.getvalue(), "image/jpeg"


def multi_dhash(img: Image.Image, size: int = 8) -> dict[str, int]:
    """Compute perceptual hashes for full frame, horizontal mirror, and center 80% crop."""
    w, h = img.size
    dx, dy = max(0, int(w * 0.1)), max(0, int(h * 0.1))
    crop = img.crop((dx, dy, max(dx + 1, w - dx), max(dy + 1, h - dy)))
    return {
        "full": dhash(img, size),
        "flip": dhash(ImageOps.mirror(img), size),
        "crop": dhash(crop, size),
    }


_AI_MARKERS = (
    "midjourney", "stable diffusion", "dall-e", "dalle", "firefly", "comfyui",
    "automatic1111", "imagen", "flux", "generative ai",
)
_EDITORS = (
    "photoshop", "gimp", "lightroom", "canva", "snapseed", "picsart", "affinity",
)


def detect_software_tamper(data: bytes) -> dict:
    """Inspect EXIF software tags, PNG text chunks and raw metadata headers for editor or AI-generator signatures."""
    texts: list[str] = []
    try:
        img = Image.open(io.BytesIO(data), formats=ALLOWED_FORMATS)
        raw_exif = img.getexif()
        tags = {ExifTags.TAGS.get(k, k): v for k, v in raw_exif.items()}
        for k in ("Software", "ProcessingSoftware", "ImageDescription"):
            if tags.get(k):
                texts.append(str(tags[k]))
        for k in ("parameters", "prompt", "Software", "Comment", "workflow"):
            if img.info.get(k):
                texts.append(str(img.info[k])[:500])
    except Exception:  # noqa: BLE001
        pass
    joined = " ".join(texts).lower()
    raw_head = data[:65536].lower()
    c2pa_present = (b"c2pa" in raw_head) or (b"jumb" in raw_head)
    ai_match = next((m for m in _AI_MARKERS if m in joined or m.encode("ascii") in raw_head), None)
    editor_match = next((m for m in _EDITORS if m in joined), None)
    if ai_match:
        return {"flagged": True, "editor": ai_match, "ai_marker": True, "c2pa_present": c2pa_present}
    if editor_match:
        return {"flagged": True, "editor": editor_match, "ai_marker": False, "c2pa_present": c2pa_present}
    return {"flagged": False, "editor": None, "ai_marker": False, "c2pa_present": c2pa_present}


def ela_score(data: bytes, quality_level: int = 90) -> float:
    """Lightweight Error Level Analysis ratio (99th percentile diff / (mean diff + 1))."""
    img = load(data)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality_level)
    recomp = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    a = np.asarray(img, dtype=np.float32)
    b = np.asarray(recomp, dtype=np.float32)
    diff = np.max(np.abs(a - b), axis=2)
    return round(float(np.percentile(diff, 99) / (float(diff.mean()) + 1.0)), 2)
