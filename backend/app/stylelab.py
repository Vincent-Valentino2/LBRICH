"""Style lab: draw the same sample beats in many styles (one Flow batch), compare, keep winners.

A style is the text the engine puts before "Scene: …" in every picture prompt, so a style that
wins here looks the same in real videos. Winners are saved as image styles (category
"Explainer") and can be set as a channel's explainer style.
"""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any

from app.config import settings
from app.explainer import DOODLE_STYLE, flow_images
from app.providers.flow import flow

LAB = settings.media_dir / "explainer" / "stylelab"

WHITE = "Pure white background (#FFFFFF) with nothing else. No text, no letters, no speech bubbles. Centered, with a wide empty white margin; nothing touches the edges."

CANDIDATES: list[dict[str, str]] = [
    {"id": "crude-paint", "name": "Crude MS Paint", "prompt": DOODLE_STYLE},
    {"id": "stick-red", "name": "Stick figures + red marker",
     "prompt": "Very simple black stick-figure doodle: round heads, dot eyes, single-line limbs, drawn with a thin black pen. "
               "Only black lines on white, plus red marker for emphasis (an arrow, a circle, an X). No fills, no shading. " + WHITE},
    {"id": "doodle-photo", "name": "Doodle + photo collage",
     "prompt": "Funny meme collage: crude black-line MS Paint doodle bodies and props, but key objects are small realistic "
               "photo cut-outs pasted on (like a real photo of the object glued onto the doodle). Flat, no shading on the doodle parts. " + WHITE},
    {"id": "whiteboard", "name": "Whiteboard marker",
     "prompt": "Quick whiteboard drawing in black dry-erase marker, simple shapes and stick people, a few blue and red marker "
               "accents, slightly streaky marker texture, like an explainer teacher's sketch. " + WHITE},
    {"id": "notebook-pencil", "name": "Notebook pencil sketch",
     "prompt": "Loose graphite pencil sketch on plain white paper, simple cartoon figures, light hatching for shadows, "
               "visible pencil strokes, no colour. " + WHITE},
    {"id": "ballpoint", "name": "Blue ballpoint doodle",
     "prompt": "Doodle drawn with a blue ballpoint pen in the margin of a school notebook: simple cartoon figures, scribbly lines, "
               "a little hatching, only blue ink. " + WHITE},
    {"id": "flat-minimal", "name": "Flat minimal cartoon",
     "prompt": "Minimal flat 2D cartoon: thick clean black outlines, 2–3 flat pastel colours, simple geometric characters with dot eyes, "
               "no gradients, no shading, no texture. " + WHITE},
    {"id": "crayon", "name": "Kid's crayon drawing",
     "prompt": "Child's crayon drawing: wobbly waxy crayon lines, bright primary colours scribbled inside shapes, naive proportions, "
               "funny and charming. " + WHITE},
    {"id": "classic", "name": "PaintExplainer classic",
     "prompt": "Minimalist 2D MS Paint style cartoon drawing, like a quick doodle made with the mouse. Thick uneven black outlines, "
               "flat solid colors, no shading, no gradients, no shadows, no text, no letters, no speech bubbles. Pure solid white "
               "background (#FFFFFF) with nothing else in it. The character is centered with a wide empty white margin around it; "
               "nothing touches the edges."},
]

# more styles to try (added Dec 2026); they get sample pictures the first time the lab draws them
CANDIDATES += [
    {"id": "marker-comic", "name": "Bold marker comic",
     "prompt": "Bold black felt-tip marker comic drawing: thick confident outlines, simple cartoon people with big expressive faces, "
               "a few halftone dots, one bright yellow accent colour, no gradients. " + WHITE},
    {"id": "highlighter", "name": "Pen + neon highlighter",
     "prompt": "Simple black fineliner doodle with neon highlighter strokes (yellow, pink, green) swiped over the key object, "
               "like study notes. Flat, no shading. " + WHITE},
    {"id": "ink-brush", "name": "Ink brush (sumi-e)",
     "prompt": "Quick black ink brush painting, sumi-e style: expressive loose brush strokes, simple figures, ink splatter, "
               "one red seal-stamp accent, no other colours. " + WHITE},
    {"id": "one-line", "name": "One continuous line",
     "prompt": "Single continuous black line drawing (one unbroken line), elegant and minimal, with one small flat colour accent. "
               "No fills, no shading. " + WHITE},
    {"id": "rubber-hose", "name": "1930s rubber-hose cartoon",
     "prompt": "Black-and-white 1930s rubber-hose cartoon: bendy noodle limbs, pie-cut eyes, white gloves, bouncy poses, "
               "clean ink lines, no grey shading, no colour. " + WHITE},
    {"id": "paper-cutout", "name": "Paper cut-out",
     "prompt": "Flat coloured construction-paper cut-out collage: simple shapes cut from paper, slightly rough edges, "
               "a very soft drop shadow under each piece, 3-4 bright colours. " + WHITE},
    {"id": "watercolor", "name": "Watercolour storybook",
     "prompt": "Loose watercolour children's-book illustration: soft colour washes, thin brown ink outlines, gentle and warm, "
               "paper texture only inside the drawing. " + WHITE},
    {"id": "pixel-art", "name": "Pixel art",
     "prompt": "16-bit retro video game pixel art: chunky pixel sprites, limited bright palette, crisp pixel edges, "
               "no anti-aliasing, no gradients. " + WHITE},
    {"id": "isometric", "name": "Flat isometric icons",
     "prompt": "Clean flat isometric illustration: small isometric objects and simple figures, bright flat colours, "
               "no outlines, subtle flat shading on the sides only. " + WHITE},
    {"id": "clay", "name": "Clay figures",
     "prompt": "Cute claymation look: small plasticine figures and props with soft rounded shapes, visible fingerprints, "
               "soft studio light, bright colours. " + WHITE},
]

SAMPLES: list[str] = [
    "a time traveler shaking hands with his younger self, both confused",
    "a fast runner chasing a tortoise that is somehow still ahead",
    "a hotel with every window lit and a long queue of guests waiting outside",
    "a person crying in a cinema seat holding a huge popcorn bucket",
]


def _run_dir(run_id: str) -> Path:
    return LAB / run_id


def load(run_id: str) -> dict[str, Any]:
    return json.loads((_run_dir(run_id) / "run.json").read_text())


def _save(run: dict[str, Any]) -> None:
    d = _run_dir(run["id"])
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "run.json.tmp"
    tmp.write_text(json.dumps(run, indent=2))
    tmp.replace(d / "run.json")


FLOW_MODELS = ["Nano Banana 2 Lite", "Nano Banana 2.1", "Nano Banana 3"]


def create(styles: list[dict[str, str]], samples: list[str], aspect: str = "1:1", model: str | None = None) -> dict[str, Any]:
    run = {"id": time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4], "created": time.time(), "aspect": aspect, "model": model,
           "styles": styles, "samples": samples, "results": {}}
    _save(run)
    return run


def all_runs() -> list[dict[str, Any]]:
    if not LAB.exists():
        return []
    out = []
    for d in sorted(LAB.iterdir(), reverse=True):
        if (d / "run.json").exists():
            out.append(json.loads((d / "run.json").read_text()))
    return out


def prompt_for(style: str, sample: str) -> str:
    return f"{style}\n\nScene: {sample}"


def draw(run_id: str, progress, only_styles: list[str] | None = None, missing_only: bool = False) -> dict[str, Any]:
    run = load(run_id)
    tasks: list[tuple[str, str]] = []
    for s in run["styles"]:
        if only_styles and s["id"] not in only_styles:
            continue
        for i, sample in enumerate(run["samples"]):
            if missing_only and (run["results"].get(s["id"], {}).get(str(i)) or {}).get("file"):
                continue
            tasks.append((f"{s['id']}|{i}", prompt_for(s["prompt"], sample)))
    done = {"n": 0}

    def on_done(key: str, data: bytes | None, msg: str) -> None:
        sid, i = key.split("|")
        cur = load(run_id)
        slot = cur["results"].setdefault(sid, {})
        if data:
            f = _run_dir(run_id) / sid / f"{i}.png"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data)
            slot[i] = {"file": f.relative_to(settings.media_dir).as_posix(), "error": None}
        else:
            slot[i] = {"file": None, "error": msg}
        _save(cur)
        done["n"] += 1
        progress(100 * done["n"] / len(tasks), f"{done['n']}/{len(tasks)} pictures")

    if not tasks:
        return run
    flow.close()  # the engine's batch drawer attaches to the same Flow Chrome
    flow_images.draw(run.get("aspect", "1:1"), tasks, on_done, timeout=300, model=run.get("model"),
                     progress=lambda m: progress(100 * done["n"] / max(1, len(tasks)), m))
    return load(run_id)


def samples_by_prompt() -> dict[str, list[str]]:
    """Every style prompt that the lab has drawn → its sample pictures (media paths), newest run first."""
    out: dict[str, list[str]] = {}
    for run in all_runs():
        for st in run.get("styles") or []:
            prompt = (st.get("prompt") or "").strip()
            if not prompt or prompt in out:
                continue
            res = (run.get("results") or {}).get(st.get("id")) or {}
            files = [res[k]["file"] for k in sorted(res, key=lambda x: int(x) if str(x).isdigit() else 99)
                     if isinstance(res[k], dict) and res[k].get("file") and (settings.media_dir / res[k]["file"]).exists()]
            if files:
                out[prompt] = files
    return out
