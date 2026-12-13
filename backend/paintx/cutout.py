"""Remove the white background of a drawing.

The reaction pictures are asked for on pure white. The white that is connected to the picture's
edge is the background; white inside the outlines (eyes, teeth, a shirt) is kept. Pixels on the
border of the background get a soft alpha ("white to alpha"), so the outline stays smooth on any
background colour. The result is cropped to the drawing plus a small margin.

No model is needed: rembg-style photo models tend to erase thin stick-figure lines.

Small marks alone in a corner (the Gemini app's sparkle watermark, a stray speck) are removed, so the crop
fits the character and not the corner.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

WORK = 512  # the background region is found at this size (fast), then refined at full size


def background_mask(rgb: np.ndarray, thresh: int = 228) -> np.ndarray:
    """True where the pixel is white background connected to the edge."""
    near = rgb.min(axis=2) >= thresh
    h, w = near.shape
    small = Image.fromarray((near * 255).astype(np.uint8), "L")
    scale = min(1.0, WORK / max(w, h))
    if scale < 1.0:
        small = small.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.BILINEAR)
        small = small.point(lambda v: 255 if v >= 250 else 0)
    padded = ImageOps.expand(small, border=1, fill=255)
    ImageDraw.floodfill(padded, (0, 0), 128, thresh=0)
    region = padded.crop((1, 1, padded.width - 1, padded.height - 1)).point(lambda v: 255 if v == 128 else 0)
    if scale < 1.0:
        region = region.resize((w, h), Image.BILINEAR).point(lambda v: 255 if v >= 128 else 0)
    return (np.asarray(region) > 0) & near


def clear_corner_specks(alpha: np.ndarray, frac: float = 0.12, max_frac: float = 0.005) -> np.ndarray:
    """Clear what sits in a corner square (`frac` of the width and height) when it is small and does not
    reach out of that square: the drawing itself has a wide margin, a watermark lives in a corner."""
    h, w = alpha.shape
    cw, chh = max(1, round(w * frac)), max(1, round(h * frac))
    fg = alpha > 0.1
    for top in (True, False):
        for left in (True, False):
            ys = slice(0, chh) if top else slice(h - chh, h)
            xs = slice(0, cw) if left else slice(w - cw, w)
            box = fg[ys, xs]
            if not box.any() or box.sum() > max_frac * h * w:
                continue
            inner_row = box[-1, :] if top else box[0, :]  # the box's sides that face the rest of the picture
            inner_col = box[:, -1] if left else box[:, 0]
            if inner_row.any() or inner_col.any():
                continue  # something crosses into the picture: part of the drawing
            alpha[ys, xs] = 0.0
    return alpha


def cut_white(src: Path, dst: Path, thresh: int = 228, band: int = 3, margin: float = 0.04) -> Path:
    img = Image.open(src).convert("RGB")
    rgb = np.asarray(img).astype(np.float32)
    bg = background_mask(rgb.astype(np.uint8), thresh)
    # band around the background: soft alpha from how dark the pixel is
    bg_img = Image.fromarray((bg * 255).astype(np.uint8), "L")
    near_bg = np.asarray(bg_img.filter(ImageFilter.MaxFilter(band * 2 + 1))) > 0
    edge = near_bg & ~bg
    alpha = np.ones(bg.shape, np.float32)
    alpha[bg] = 0.0
    darkness = (255.0 - rgb.min(axis=2)) / 255.0
    soft = np.clip(darkness / 0.6, 0.0, 1.0)  # mid grey edge pixels count as solid
    alpha[edge] = soft[edge]
    clear_corner_specks(alpha)
    out = rgb.copy()
    a = np.maximum(alpha[..., None], 1e-3)
    unwhite = (rgb - 255.0 * (1.0 - a)) / a  # take the white out of the edge colour
    out[edge] = np.clip(unwhite[edge], 0, 255)
    rgba = np.dstack([out, alpha * 255.0]).round().astype(np.uint8)
    res = Image.fromarray(rgba, "RGBA")
    box = res.getchannel("A").point(lambda v: 255 if v > 24 else 0).getbbox()
    if box:
        m = round(margin * max(res.size))
        box = (max(0, box[0] - m), max(0, box[1] - m), min(res.width, box[2] + m), min(res.height, box[3] + m))
        res = res.crop(box)
    dst.parent.mkdir(parents=True, exist_ok=True)
    res.save(dst, "PNG")
    return dst
