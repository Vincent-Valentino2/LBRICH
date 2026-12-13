"""Gemini image API client (REST, no SDK).

Google moved image generation to the Interactions API (`/v1beta/interactions`, `response_format`)
while older docs use `generateContent` (`generationConfig.imageConfig`). With api="auto" the client
tries Interactions first and falls back to generateContent if that endpoint is refused, then
remembers which one worked. Images are found in either response shape.

Set the key to "fake" (or PAINTX_FAKE_GEMINI=1) to draw placeholder doodles locally (a stick figure on
white with the prompt written under it): no network, no cost. Useful for trying the workflow and for tests.

(Copied from AiMovie Studio's client.)
"""

from __future__ import annotations

import base64
import io
import json
import os
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import certifi
from PIL import Image, ImageDraw, ImageFont

BASE = "https://generativelanguage.googleapis.com/v1beta"
API_REVISION = "2026-05-20"
_working_api: dict[str, str] = {}  # model -> api that worked


class GeminiError(Exception):
    pass


class GeminiRefused(GeminiError):
    """The model answered without an image (safety block or a text-only reply)."""


@dataclass
class ImageResult:
    data: bytes
    mime: str
    text: str = ""
    api: str = ""
    notes: list[str] = field(default_factory=list)


def _mime(p: Path) -> str:
    return {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}.get(p.suffix.lower(), "image/png")


def _b64(p: Path) -> str:
    return base64.b64encode(p.read_bytes()).decode()


def _post(url: str, body: dict, headers: dict[str, str], timeout: int = 180) -> dict:
    """One HTTP POST. Separate so tests can replace it."""
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    try:
        # Use the bundled public CA roots consistently across macOS Python builds;
        # some installations have an empty OpenSSL trust path and reject Google's cert.
        context = ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(req, timeout=timeout, context=context) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:600]
        try:
            detail = json.loads(detail).get("error", {}).get("message", detail)
        except Exception:  # noqa: BLE001
            pass
        if e.code == 429:
            raise QuotaError(e.code, detail) from None
        raise HTTPFailure(e.code, detail) from None
    except urllib.error.URLError as e:
        raise GeminiError(f"network error: {e.reason}") from None


class HTTPFailure(GeminiError):
    def __init__(self, code: int, detail: str):
        super().__init__(f"Gemini API error {code}: {detail}")
        self.code, self.detail = code, detail


class QuotaError(HTTPFailure):
    """429. `no_quota`: the key's project is on the free tier, which has no image quota at all, so
    retrying is pointless until billing is turned on."""

    def __init__(self, code: int, detail: str):
        super().__init__(code, detail)
        self.no_quota = "limit: 0" in detail or "Free Tier" in detail
        if self.no_quota:
            self.args = ("This Gemini key has no image quota: its Google project is on the free tier. Turn on "
                         "billing for that project (aistudio.google.com/apikey → Set up billing), or make the "
                         "picture in the Gemini app and drop it in.",)
        else:
            self.args = (f"Gemini rate limit, wait a minute and try again ({detail[:200]})",)


def interactions_body(model: str, prompt: str, refs: list[Path], aspect: str, size: str) -> dict:
    return {
        "model": model,
        "input": [{"type": "text", "text": prompt},
                  *[{"type": "image", "mime_type": _mime(r), "data": _b64(r)} for r in refs]],
        "response_format": {"type": "image", "aspect_ratio": aspect, "image_size": size},
    }


def generate_content_body(prompt: str, refs: list[Path], aspect: str, size: str) -> dict:
    return {
        "contents": [{"parts": [{"text": prompt},
                                *[{"inline_data": {"mime_type": _mime(r), "data": _b64(r)}} for r in refs]]}],
        "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": aspect, "imageSize": size}},
    }


def find_image(resp: Any) -> tuple[Optional[tuple[str, str]], list[str]]:
    """(mime, base64) of the last image anywhere in the response, plus any text parts."""
    images: list[tuple[str, str]] = []
    texts: list[str] = []

    def walk(o: Any) -> None:
        if isinstance(o, dict):
            inline = o.get("inlineData") or o.get("inline_data")
            if isinstance(inline, dict) and inline.get("data"):
                images.append((inline.get("mimeType") or inline.get("mime_type") or "image/png", inline["data"]))
            elif o.get("type") == "image" and isinstance(o.get("data"), str):
                images.append((o.get("mime_type") or o.get("mimeType") or "image/png", o["data"]))
            if isinstance(o.get("text"), str) and o.get("type", "text") == "text":
                texts.append(o["text"])
            for k, v in o.items():
                if k not in ("inlineData", "inline_data", "data"):
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(resp)
    reasons = []
    if isinstance(resp, dict):
        for c in resp.get("candidates", []) or []:
            if c.get("finishReason") not in (None, "STOP"):
                reasons.append(str(c.get("finishReason")))
        fb = resp.get("promptFeedback", {}) or {}
        if fb.get("blockReason"):
            reasons.append(str(fb["blockReason"]))
    return (images[-1] if images else None), texts + reasons


def _fake(prompt: str, refs: list[Path], aspect: str) -> ImageResult:
    """A doodle on white, like the real thing, so the cutout and layout can be tried for free."""
    import hashlib
    import textwrap

    w, h = (int(x) for x in aspect.split(":"))
    W = 768
    H = round(W * h / w)
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    seed = int(hashlib.sha1(prompt.encode()).hexdigest()[:6], 16)
    col = [(240, 90, 90), (90, 160, 240), (250, 200, 60), (120, 200, 120), (190, 120, 230)][seed % 5]
    cx, top = W // 2, H // 2 - 250
    d.ellipse((cx - 90, top, cx + 90, top + 180), fill="white", outline="black", width=9)
    d.ellipse((cx - 45, top + 70, cx - 25, top + 90), fill="black")
    d.ellipse((cx + 25, top + 70, cx + 45, top + 90), fill="black")
    d.arc((cx - 40, top + 95, cx + 40, top + 145), 20 if seed % 2 else 200, 160 if seed % 2 else 340, fill="black", width=7)
    d.line((cx, top + 180, cx, top + 380), fill="black", width=10)
    d.rectangle((cx - 55, top + 205, cx + 55, top + 330), fill=col, outline="black", width=8)
    a = (seed % 7) * 18
    d.line((cx, top + 230, cx - 150, top + 150 + a), fill="black", width=10)
    d.line((cx, top + 230, cx + 150, top + 330 - a), fill="black", width=10)
    d.line((cx, top + 380, cx - 80, top + 520), fill="black", width=10)
    d.line((cx, top + 380, cx + 80, top + 520), fill="black", width=10)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 22)
    except OSError:
        font = ImageFont.load_default()
    scene = prompt.rsplit("Scene:", 1)[-1].strip()[:140]
    d.multiline_text((cx, top + 560), "\n".join(textwrap.wrap(scene, 46)[:3]), fill="black", font=font,
                     anchor="ma", align="center")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return ImageResult(buf.getvalue(), "image/png", api="fake")


def generate(prompt: str, refs: list[Path], *, key: str, model: str, aspect: str = "9:16",
             size: str = "2K", api: str = "auto", timeout: int = 180) -> ImageResult:
    if key == "fake" or model == "fake" or os.environ.get("PAINTX_FAKE_GEMINI") == "1":
        return _fake(prompt, refs, aspect)
    order = {"interactions": ["interactions"], "generate_content": ["generate_content"]}.get(
        api, [_working_api[model]] if model in _working_api else ["interactions", "generate_content"])
    last: Optional[Exception] = None
    for which in order:
        try:
            if which == "interactions":
                resp = _post(f"{BASE}/interactions", interactions_body(model, prompt, refs, aspect, size),
                             {"x-goog-api-key": key, "Api-Revision": API_REVISION}, timeout)
            else:
                resp = _post(f"{BASE}/models/{model}:generateContent", generate_content_body(prompt, refs, aspect, size),
                             {"x-goog-api-key": key}, timeout)
        except HTTPFailure as e:
            last = e
            # wrong endpoint/shape for this model: try the other API. Auth/quota errors are final.
            if api == "auto" and e.code in (400, 404) and which == "interactions" and len(order) > 1:
                continue
            raise
        img, texts = find_image(resp)
        if not img:
            msg = " ".join(t.strip() for t in texts if t.strip())[:400] or "no image in the response"
            raise GeminiRefused(msg)
        _working_api[model] = which
        return ImageResult(base64.b64decode(img[1]), img[0], text=" ".join(texts)[:400], api=which)
    raise last or GeminiError("no API to try")


def fit_aspect(data: bytes, aspect: str, tolerance: float = 0.02) -> tuple[bytes, str, list[str]]:
    """Gemini sometimes ignores the ratio when references are attached: centre-crop to it.
    Returns (bytes, extension, notes)."""
    img = Image.open(io.BytesIO(data))
    w, h = img.size
    aw, ah = (int(x) for x in aspect.split(":"))
    want = aw / ah
    have = w / h
    notes: list[str] = []
    if abs(have - want) / want > tolerance:
        if have > want:
            nw = round(h * want)
            box = ((w - nw) // 2, 0, (w - nw) // 2 + nw, h)
        else:
            nh = round(w / want)
            box = (0, (h - nh) // 2, w, (h - nh) // 2 + nh)
        img = img.crop(box)
        notes.append(f"came back {w}x{h}, cropped to {aspect}")
    if not notes:
        ext = {"JPEG": ".jpg", "WEBP": ".webp"}.get((img.format or "PNG").upper(), ".png")
        return data, ext, notes
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue(), ".png", notes
