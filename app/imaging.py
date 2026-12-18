"""Image download + palette extraction helpers."""
from __future__ import annotations

import io
from typing import List, Optional

import numpy as np
import requests
from PIL import Image

from .color import extract_palette

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def download_image(url: str, timeout: int = 30) -> Optional[Image.Image]:
    try:
        resp = requests.get(url, headers={"User-Agent": UA, "Accept": "image/*"}, timeout=timeout)
        if resp.status_code != 200:
            return None
        return Image.open(io.BytesIO(resp.content)).convert("RGB")
    except Exception:
        return None


def image_palette(url: str, max_colors: int = 8, max_side: int = 220) -> List[dict]:
    """Download an image and return its dominant palette (list of {hex, share})."""
    img = download_image(url)
    if img is None:
        return []
    img.thumbnail((max_side, max_side))
    pixels = np.asarray(img, dtype=np.uint8).reshape(-1, 3)
    # drop pixels that are almost pure white (typical studio background)
    mask = ~((pixels[:, 0] > 246) & (pixels[:, 1] > 246) & (pixels[:, 2] > 246))
    if mask.sum() > len(pixels) * 0.15:
        pixels = pixels[mask]
    return extract_palette(pixels, max_colors=max_colors)
