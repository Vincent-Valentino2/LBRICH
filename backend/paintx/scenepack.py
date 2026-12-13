"""Scene packs: list videos written scene by scene with ready-made image prompts and character sheets (the
ScriptMaker "16:9 list video" format). Converted to an ordinary manifest on import:

- each item's scenes become its beats, grouped into paragraphs by their "beat" name ("Cold open", ...);
- a scene's first image is the beat's picture; a second one (the right-hand panel) is an extra picture that
  comes in on its cue word;
- each picture keeps the character sheets it names (REF-...) and its own shape (16:9 or a 1:1 panel);
- the prompts already carry the whole style, so the channel's style is not added (prompt_style ""), and the
  pictures fill their frame (full_frame: no white cut-out). A prompt without a style gets the pack's style line.
"""

from __future__ import annotations

import re
from typing import Any

ASPECT_RE = re.compile(r"\b(\d{1,2}:\d{1,2})\b")


def is_scene_pack(d: Any) -> bool:
    return isinstance(d, dict) and any(isinstance(it, dict) and "scenes" in it for it in d.get("items") or [])


def _aspect(prompt: str, default: str = "16:9") -> str:
    m = ASPECT_RE.search(prompt[:80])
    return m.group(1) if m else default


def _styled(prompt: str, style: str) -> str:
    """Prompts written in full have a "Style:" part; a bare one (the outro's) gets the pack's style."""
    if not prompt or "Style:" in prompt or not style:
        return prompt
    return f"Horizontal 16:9 image. {prompt.strip().rstrip('.')}. {style}"


def _beat(scene: dict, style: str) -> dict:
    imgs = scene.get("images") or []
    first = imgs[0] if imgs else {}
    prompt = _styled(first.get("image_prompt", ""), style)
    beat = {"say": scene.get("narration", ""), "say_id": scene.get("narration_id"),
            "picture": prompt, "text": scene.get("text"), "text_id": scene.get("text_id"),
            "camera": scene.get("camera") or "auto", "refs": first.get("characters") or [],
            "aspect": _aspect(prompt) if prompt else None}
    beat["more"] = [{"picture": _styled(im.get("image_prompt", ""), style), "at": im.get("cue"),
                     "refs": im.get("characters") or [], "aspect": _aspect(im.get("image_prompt", ""))}
                    for im in imgs[1:4]]
    return beat


def _outro_beat(b: dict, style: str) -> dict:
    prompt = _styled(b.get("picture") or "", style)
    return {"say": b.get("say", ""), "say_id": b.get("say_id"), "picture": prompt, "text": b.get("text"),
            "text_id": b.get("text_id"), "camera": b.get("camera") or "auto", "sfx": b.get("sfx"),
            "aspect": _aspect(prompt) if prompt else None}


def convert(d: dict) -> dict:
    st = d.get("style") or {}
    style = " ".join(x for x in (st.get("style_line", ""), st.get("avoid_line", "")) if x).strip()
    style = f"Style: {style}" if style and not style.startswith("Style:") else style
    items = []
    for it in d["items"]:
        groups: list[dict] = []
        last = object()
        for sc in it.get("scenes") or []:
            if sc.get("beat") != last or not groups:
                groups.append({"beats": []})
                last = sc.get("beat")
            groups[-1]["beats"].append(_beat(sc, style))
        items.append({"name": it["name"], "name_id": it.get("name_id"), "icon_query": it.get("icon_query"),
                      "icon_source": it.get("icon_source") or "tmdb",
                      "is_short_highlight": bool(it.get("is_short_highlight")),
                      "short_hook": it.get("short_hook"), "short_hook_id": it.get("short_hook_id"),
                      "segments": groups,
                      "characters": [{"ref": c["ref"], "name": c.get("name", ""), "look": c.get("look", ""),
                                      "sheet_prompt": c["sheet_prompt"]}
                                     for c in it.get("characters") or [] if c.get("sheet_prompt")]})
    outro = d.get("outro") or []
    outro_segs = [{"beats": [_outro_beat(b, style) for b in (seg.get("beats") or [seg])]} for seg in outro]
    return {"video_title": d.get("video_title") or d.get("title"),
            "video_title_id": d.get("video_title_id") or d.get("title_id"),
            "theme_bg_color": d.get("theme_bg_color"),
            "prompt_style": "", "full_frame": True,
            "intro": d.get("intro") or [], "items": items, "outro": outro_segs}
