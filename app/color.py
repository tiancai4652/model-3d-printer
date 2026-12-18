"""Color science: sRGB -> CIELAB, CIEDE2000, palette extraction (k-means in Lab)."""
from __future__ import annotations

import colorsys
import math
from typing import Iterable, List, Sequence, Tuple

import numpy as np

# --- sRGB <-> CIELAB (D65) -------------------------------------------------


def _srgb_to_linear(c: np.ndarray) -> np.ndarray:
    c = c.astype(np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def normalize_hex(value: str) -> str:
    """Normalise #RRGGBB / RRGGBB / #RRGGBBAA / 0xRRGGBB to #RRGGBB."""
    if value is None:
        raise ValueError("empty color")
    text = str(value).strip()
    if text.lower().startswith("0x"):
        text = text[2:]
    text = text.lstrip("#")
    if len(text) == 8:  # drop alpha
        text = text[:6]
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6:
        raise ValueError("invalid hex color: %r" % value)
    int(text, 16)
    return "#" + text.upper()


def hex_to_rgb(value: str) -> Tuple[int, int, int]:
    value = normalize_hex(value).lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def rgb_to_hex(rgb: Sequence[float]) -> str:
    r, g, b = (max(0, min(255, int(round(x)))) for x in rgb)
    return "#%02X%02X%02X" % (r, g, b)


def rgb_to_lab(rgb: Sequence[float]) -> Tuple[float, float, float]:
    r, g, b = _srgb_to_linear(np.array(rgb, dtype=np.float64) / 255.0)
    # sRGB D65 -> XYZ
    x = r * 0.4124564 + g * 0.3575761 + b * 0.1804375
    y = r * 0.2126729 + g * 0.7151522 + b * 0.0721750
    z = r * 0.0193339 + g * 0.1191920 + b * 0.9503041
    # D65 reference white
    xn, yn, zn = 0.95047, 1.0, 1.08883

    def f(t: float) -> float:
        return t ** (1.0 / 3.0) if t > 0.008856 else (7.787 * t + 16.0 / 116.0)

    fx, fy, fz = f(x / xn), f(y / yn), f(z / zn)
    return (116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz))


def hex_to_lab(value: str) -> Tuple[float, float, float]:
    return rgb_to_lab(hex_to_rgb(value))


def _lab_to_xyz(lab: Tuple[float, float, float]) -> Tuple[float, float, float]:
    L, a, b = lab
    fy = (L + 16.0) / 116.0
    fx = fy + a / 500.0
    fz = fy - b / 200.0

    def finv(t: float) -> float:
        return t ** 3 if t ** 3 > 0.008856 else (t - 16.0 / 116.0) / 7.787

    xn, yn, zn = 0.95047, 1.0, 1.08883
    return finv(fx) * xn, finv(fy) * yn, finv(fz) * zn


def lab_to_hex(lab: Tuple[float, float, float]) -> str:
    x, y, z = _lab_to_xyz(lab)
    r = x * 3.2404542 + y * -1.5371385 + z * -0.4985314
    g = x * -0.9692660 + y * 1.8760108 + z * 0.0415560
    b = x * 0.0556434 + y * -0.2040259 + z * 1.0572252

    def gamma(t: float) -> float:
        t = max(0.0, min(1.0, t))
        return 12.92 * t if t <= 0.0031308 else 1.055 * (t ** (1.0 / 2.4)) - 0.055

    return rgb_to_hex((gamma(r) * 255.0, gamma(g) * 255.0, gamma(b) * 255.0))


# --- CIEDE2000 -------------------------------------------------------------


def ciede2000(
    lab1: Tuple[float, float, float], lab2: Tuple[float, float, float]
) -> float:
    """CIEDE2000 color difference (kL=kC=kH=1)."""
    L1, a1, b1 = lab1
    L2, a2, b2 = lab2
    C1 = math.hypot(a1, b1)
    C2 = math.hypot(a2, b2)
    Cbar = (C1 + C2) / 2.0
    G = 0.5 * (1.0 - math.sqrt(Cbar ** 7 / (Cbar ** 7 + 25.0 ** 7)))
    a1p = (1.0 + G) * a1
    a2p = (1.0 + G) * a2
    C1p = math.hypot(a1p, b1)
    C2p = math.hypot(a2p, b2)

    def hue(a: float, b: float) -> float:
        if a == 0 and b == 0:
            return 0.0
        h = math.degrees(math.atan2(b, a))
        return h + 360.0 if h < 0 else h

    h1p = hue(a1p, b1)
    h2p = hue(a2p, b2)
    dLp = L2 - L1
    dCp = C2p - C1p
    if C1p * C2p == 0:
        dhp = 0.0
    else:
        dhp = h2p - h1p
        if dhp > 180:
            dhp -= 360
        elif dhp < -180:
            dhp += 360
    dHp = 2.0 * math.sqrt(C1p * C2p) * math.sin(math.radians(dhp / 2.0))
    Lbarp = (L1 + L2) / 2.0
    Cbarp = (C1p + C2p) / 2.0
    if C1p * C2p == 0:
        hbarp = h1p + h2p
    else:
        dh = abs(h1p - h2p)
        if dh <= 180:
            hbarp = (h1p + h2p) / 2.0
        elif h1p + h2p < 360:
            hbarp = (h1p + h2p + 360.0) / 2.0
        else:
            hbarp = (h1p + h2p - 360.0) / 2.0

    T = (
        1.0
        - 0.17 * math.cos(math.radians(hbarp - 30.0))
        + 0.24 * math.cos(math.radians(2.0 * hbarp))
        + 0.32 * math.cos(math.radians(3.0 * hbarp + 6.0))
        - 0.20 * math.cos(math.radians(4.0 * hbarp - 63.0))
    )
    dtheta = 30.0 * math.exp(-(((hbarp - 275.0) / 25.0) ** 2))
    Rc = 2.0 * math.sqrt(Cbarp ** 7 / (Cbarp ** 7 + 25.0 ** 7))
    Sl = 1.0 + (0.015 * ((Lbarp - 50.0) ** 2)) / math.sqrt(
        20.0 + ((Lbarp - 50.0) ** 2)
    )
    Sc = 1.0 + 0.045 * Cbarp
    Sh = 1.0 + 0.015 * Cbarp * T
    Rt = -math.sin(math.radians(2.0 * dtheta)) * Rc
    return math.sqrt(
        (dLp / Sl) ** 2
        + (dCp / Sc) ** 2
        + (dHp / Sh) ** 2
        + Rt * (dCp / Sc) * (dHp / Sh)
    )


def delta_e_hex(a: str, b: str) -> float:
    return ciede2000(hex_to_lab(a), hex_to_lab(b))


# --- Palette extraction ----------------------------------------------------


def _kmeans(
    data: np.ndarray, k: int, n_init: int = 4, max_iter: int = 40, seed: int = 7
) -> Tuple[np.ndarray, np.ndarray]:
    """Simple k-means++ on (n, 3) Lab points. Returns (centers, weights)."""
    rng = np.random.default_rng(seed)
    n = data.shape[0]
    k = max(1, min(k, n))
    best_inertia = None
    best_centers = None
    for _ in range(n_init):
        centers = [data[rng.integers(n)]]
        for _c in range(1, k):
            d = np.min(
                ((data[:, None, :] - np.array(centers)[None, :, :]) ** 2).sum(-1),
                axis=1,
            )
            total = d.sum()
            if total <= 0:
                centers.append(data[rng.integers(n)])
                continue
            probs = d / total
            centers.append(data[rng.choice(n, p=probs)])
        centers_arr = np.array(centers, dtype=np.float64)
        for _it in range(max_iter):
            dists = ((data[:, None, :] - centers_arr[None, :, :]) ** 2).sum(-1)
            labels = dists.argmin(axis=1)
            new_centers = centers_arr.copy()
            for c in range(k):
                mask = labels == c
                if mask.any():
                    new_centers[c] = data[mask].mean(axis=0)
            if np.allclose(new_centers, centers_arr):
                centers_arr = new_centers
                break
            centers_arr = new_centers
        dists = ((data[:, None, :] - centers_arr[None, :, :]) ** 2).sum(-1)
        labels = dists.argmin(axis=1)
        inertia = float(dists[np.arange(n), labels].sum())
        if best_inertia is None or inertia < best_inertia:
            best_inertia = inertia
            best_centers = centers_arr
    assert best_centers is not None
    dists = ((data[:, None, :] - best_centers[None, :, :]) ** 2).sum(-1)
    labels = dists.argmin(axis=1)
    counts = np.array([(labels == c).sum() for c in range(best_centers.shape[0])])
    return best_centers, counts


def extract_palette(
    rgb_pixels: np.ndarray,
    max_colors: int = 8,
    min_share: float = 0.06,
    merge_delta: float = 9.0,
) -> List[dict]:
    """Extract a dominant color palette from an (n, 3) array of RGB pixels.

    Returns list of {"hex": ..., "share": 0..1} sorted by share desc.
    """
    if rgb_pixels.size == 0:
        return []
    pixels = rgb_pixels.reshape(-1, 3).astype(np.float64)
    # near-uniform sampling cap keeps k-means fast
    if pixels.shape[0] > 4000:
        idx = np.linspace(0, pixels.shape[0] - 1, 4000).astype(int)
        pixels = pixels[idx]
    # drop pure white background-ish pixels only when they dominate
    labs = np.array([rgb_to_lab(p) for p in pixels])
    centers, counts = _kmeans(labs, max_colors)
    total = counts.sum()
    order = np.argsort(-counts)
    palette: List[dict] = []
    for idx in order:
        share = float(counts[idx]) / float(total)
        lab = tuple(float(x) for x in centers[idx])  # type: ignore[assignment]
        if share < min_share:
            continue
        hex_value = lab_to_hex(lab)  # type: ignore[arg-type]
        merged = False
        for entry in palette:
            if ciede2000(hex_to_lab(entry["hex"]), lab) < merge_delta:  # type: ignore[arg-type]
                entry["share"] += share
                merged = True
                break
        if not merged:
            palette.append({"hex": hex_value, "share": share})
    palette.sort(key=lambda e: -e["share"])
    # re-normalise shares after merging
    total_share = sum(e["share"] for e in palette) or 1.0
    for entry in palette:
        entry["share"] = round(entry["share"] / total_share, 4)
    return palette


def is_hex(value: str) -> bool:
    try:
        hex_to_rgb(value)
        return True
    except Exception:
        return False


def darken(hex_value: str, factor: float = 0.8) -> str:
    r, g, b = hex_to_rgb(hex_value)
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    l = max(0.0, min(1.0, l * factor))
    return rgb_to_hex([c * 255.0 for c in colorsys.hls_to_rgb(h, l, s)])


def unique_colors(colors: Iterable[str], threshold: float = 6.0) -> List[str]:
    out: List[str] = []
    for c in colors:
        if not is_hex(c):
            continue
        if all(delta_e_hex(c, o) >= threshold for o in out):
            out.append(c.upper())
    return out
