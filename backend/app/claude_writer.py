"""Write script packs with the user's own Claude Code CLI (headless), asking questions first.

Two steps, one Claude conversation:
  1. `script.questions`: Claude reads the brief + pack format and returns 3-6 questions (JSON schema enforced).
  2. `script.write`: the answers go back into the same session (`--resume`), Claude writes the pack, LBRich imports
     it through the normal importers. If the importer rejects it, Claude gets the error and one more try.

Claude runs with no tools (`--tools ""`), no settings, no MCP servers and in an empty folder: it can only write text.
Drafts (brief, questions, answers, result) are kept in media/scripts/<id>.json so "Write again" reuses the answers.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.config import settings
from app.jobs import JobCancelled, JobContext, check_cancel, handler

DIR = settings.media_dir / "scripts"
SETTINGS_FILE = DIR / "settings.json"
MODELS = ["", "opus", "sonnet", "haiku"]  # "" = whatever the CLI uses by default
_LOCK = threading.Lock()


class WriterError(RuntimeError):
    pass


# ---------------- the CLI ----------------
def claude_bin() -> str | None:
    custom = os.environ.get("LBRICH_CLAUDE_BIN")
    if custom:
        return custom
    found = shutil.which("claude")
    if found:
        return found
    for p in (Path.home() / ".local/bin/claude", Path("/opt/homebrew/bin/claude"), Path("/usr/local/bin/claude")):
        if p.exists():
            return str(p)
    return None


def _env() -> dict[str, str]:
    """The backend's environment minus anything a parent Claude session put there (it would hijack the auth)."""
    env = {k: v for k, v in os.environ.items() if not (k == "CLAUDECODE" or k.startswith("CLAUDE_CODE_") or k.startswith("CLAUDE_AGENT_"))}
    if "CLAUDE_CODE_ENTRYPOINT" in os.environ:  # started from inside the Claude app: its proxy isn't ours to use
        env.pop("ANTHROPIC_BASE_URL", None)
    return env


def _workdir() -> Path:
    d = Path(tempfile.gettempdir()) / "lbrich-claude-writer"  # empty folder: no CLAUDE.md, no project to read
    d.mkdir(exist_ok=True)
    return d


_status_cache: tuple[float, dict[str, Any]] | None = None


def status(fresh: bool = False) -> dict[str, Any]:
    """Is the CLI installed and signed in? Cached for 30 s (it's a subprocess)."""
    global _status_cache
    if not fresh and _status_cache and time.time() - _status_cache[0] < 30:
        return {**_status_cache[1], "model": get_settings()["model"]}
    out: dict[str, Any] = {"installed": False, "signed_in": False, "version": None, "auth": None, "path": None, "error": None}
    exe = claude_bin()
    if exe:
        out["path"] = exe
        try:
            v = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=20, env=_env(), cwd=_workdir())
            out["installed"] = v.returncode == 0
            out["version"] = (v.stdout or "").strip().split(" ")[0] or None
            a = subprocess.run([exe, "auth", "status"], capture_output=True, text=True, timeout=20, env=_env(), cwd=_workdir())
            info = json.loads(a.stdout or "{}")
            out["auth"] = info.get("authMethod")
            out["signed_in"] = bool(info.get("loggedIn")) or bool(os.environ.get("ANTHROPIC_API_KEY"))
            if os.environ.get("ANTHROPIC_API_KEY") and not info.get("loggedIn"):
                out["auth"] = "api key"
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as e:
            out["error"] = str(e)[:300]
    _status_cache = (time.time(), out)
    return {**out, "model": get_settings()["model"]}


def get_settings() -> dict[str, Any]:
    try:
        s = json.loads(SETTINGS_FILE.read_text())
    except (OSError, json.JSONDecodeError):
        s = {}
    return {"model": s.get("model", "")}


def put_settings(model: str) -> dict[str, Any]:
    if model not in MODELS:
        raise WriterError(f"Unknown model {model!r}")
    DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps({"model": model}))
    return get_settings()


def run_claude(ctx: JobContext, prompt: str, *, system: str, schema: dict | None = None, resume: str | None = None,
               label: str = "Claude is writing", start: float = 5, end: float = 90, timeout: float = 900) -> dict[str, Any]:
    """One headless turn. Returns the CLI's JSON result (result, structured_output, session_id). Cancel kills it."""
    exe = claude_bin()
    if not exe:
        raise WriterError("The Claude CLI isn't installed. Install Claude Code, then try again (Settings → Claude).")
    cmd = [exe, "-p", "--output-format", "json", "--tools", "", "--setting-sources", "", "--strict-mcp-config",
           "--disable-slash-commands", "--system-prompt", system]
    model = get_settings()["model"]
    if model:
        cmd += ["--model", model]
    if schema:
        cmd += ["--json-schema", json.dumps(schema)]
    if resume:
        cmd += ["--resume", resume]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            env=_env(), cwd=_workdir())
    out: dict[str, str] = {}

    def talk() -> None:
        o, e = proc.communicate(prompt)
        out["stdout"], out["stderr"] = o or "", e or ""

    t = threading.Thread(target=talk, daemon=True)
    t.start()
    t0 = time.time()
    try:
        while t.is_alive():
            t.join(timeout=2)
            el = time.time() - t0
            if el > timeout:
                proc.kill()
                raise WriterError(f"Claude took longer than {int(timeout // 60)} minutes; try again or pick a faster model")
            # creep towards `end` so the bar moves; Claude doesn't report its own progress
            ctx.progress(start + (end - start) * (1 - 1 / (1 + el / 60)), f"{label}… {int(el // 60)}:{int(el % 60):02d}")
    except BaseException:
        if proc.poll() is None:
            proc.kill()
        raise
    raw = out.get("stdout", "").strip()
    try:
        res = json.loads(raw.splitlines()[-1] if raw else "{}")
    except json.JSONDecodeError as e:
        raise WriterError(f"Claude CLI gave no result: {(out.get('stderr') or raw)[-400:]}") from e
    if res.get("is_error") or proc.returncode not in (0, None):
        msg = str(res.get("result") or out.get("stderr") or "unknown error")
        if "login" in msg.lower() or "not logged in" in msg.lower():
            msg = "The Claude CLI isn't signed in. Open Terminal, run: claude auth login (once), then try again."
        raise WriterError(f"Claude: {msg[:500]}")
    return res


# ---------------- drafts ----------------
def _now() -> str:
    return datetime.now(UTC).isoformat()


def _path(did: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{12}", did):
        raise FileNotFoundError(did)
    return DIR / f"{did}.json"


def load(did: str) -> dict[str, Any]:
    return json.loads(_path(did).read_text())


def save(d: dict[str, Any]) -> dict[str, Any]:
    DIR.mkdir(parents=True, exist_ok=True)
    d["updated"] = _now()
    with _LOCK:
        tmp = _path(d["id"]).with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1))
        tmp.replace(_path(d["id"]))
    return d


def create(fmt: str, brief: dict[str, Any], format_prompt: str = "", channel_id: str | None = None,
           rewrite_of: str | None = None) -> dict[str, Any]:
    if fmt not in ("cinematic", "explainer"):
        raise WriterError("format must be cinematic or explainer")
    if rewrite_of and fmt != "explainer":
        raise WriterError("Rewrite is only for explainers so far")
    if rewrite_of:
        _current_script(rewrite_of)  # fail now, not inside the job, if the project is gone
    d = {"rewrite_of": rewrite_of, "id": uuid.uuid4().hex[:12], "format": fmt, "brief": brief, "format_prompt": format_prompt, "channel_id": channel_id,
         "session_id": None, "questions": [], "answers": {}, "skipped": False, "status": "new", "project_id": None,
         "error": None, "created": _now()}
    return save(d)


def all_drafts(project_id: str | None = None) -> list[dict[str, Any]]:
    if not DIR.exists():
        return []
    out = []
    for f in DIR.glob("*.json"):
        if f.name == "settings.json":
            continue
        try:
            d = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if project_id is None or d.get("project_id") == project_id:
            out.append({k: v for k, v in d.items() if k != "format_prompt"})
    return sorted(out, key=lambda d: d.get("updated") or "", reverse=True)


# ---------------- prompts ----------------
SYSTEM = (
    "You are the script writer inside LBRich, a YouTube video studio app. You write complete, original video script packs "
    "as JSON that the app turns into videos (narration voice, pictures drawn by an image model, edits). You have no tools: "
    "you only write text. Narration is always your own words: never quote or translate film dialogue or copyrighted text. "
    "Character designs are original looks, never an actor's likeness."
)

QUESTION_SCHEMA = {
    "type": "object",
    "properties": {
        "questions": {
            "type": "array", "minItems": 3, "maxItems": 6,
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "snake_case"},
                    "question": {"type": "string"},
                    "why": {"type": "string", "description": "one short line: what this changes in the script"},
                    "options": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 5},
                    "allow_custom": {"type": "boolean"},
                    "multi": {"type": "boolean", "description": "true when more than one option can be picked"},
                },
                "required": ["id", "question", "why", "options", "allow_custom"],
            },
        },
    },
    "required": ["questions"],
}


def _channel_line(channel_id: str | None) -> str:
    if not channel_id:
        return ""
    from app.db import session_scope
    from app.models import Channel

    with session_scope() as db:
        ch = db.get(Channel, channel_id)
        if not ch:
            return ""
        return f"Channel: {ch.name} ({ch.platform}, niche: {ch.niche_id})\n"


def _explainer_format() -> str:
    import paintx

    return (Path(paintx.__file__).parent / "SCRIPT_FORMAT.md").read_text(encoding="utf-8")


def _current_script(pid: str) -> tuple[str, str]:
    """(title, script JSON) of an existing explainer, in the same format the importer reads."""
    from app import explainer as ex

    try:
        m = ex.store(pid).load().manifest
    except FileNotFoundError as e:
        raise WriterError("That explainer doesn't exist any more") from e
    return m.video_title, json.dumps(m.model_dump(mode="json", by_alias=True, exclude_none=True, exclude_defaults=True), ensure_ascii=False)


def earlier_choices(pid: str) -> dict[str, Any] | None:
    """The brief, questions and answers from the last time Claude wrote this project (for Rewrite)."""
    for d in all_drafts(pid):
        if d.get("questions") or d.get("brief"):
            return {"brief": d.get("brief") or {}, "questions": d.get("questions") or [], "answers": d.get("answers") or {}}
    return None


def brief_text(d: dict[str, Any]) -> str:
    b = d["brief"]
    head = _channel_line(d.get("channel_id"))
    if d["format"] == "explainer" and d.get("rewrite_of"):
        title, script = _current_script(d["rewrite_of"])
        prev = b.get("earlier") or {}
        earlier = ""
        if prev.get("answers"):
            qs = {q["id"]: q["question"] for q in prev.get("questions") or []}
            earlier = "Choices from when it was first written:\n" + "\n".join(
                f"- {qs.get(k, 'Notes' if k == '_notes' else k)} → {', '.join(v) if isinstance(v, list) else v}"
                for k, v in prev["answers"].items() if v) + "\n"
        return head + (
            "This is a REWRITE of an existing explainer video, not a new one.\n"
            f"What the creator wants changed: {b.get('instructions') or '(make it better: stronger hook, tighter beats, better jokes)'}\n"
            f"{earlier}"
            f'Rules for a rewrite: keep "video_title" exactly "{title}" (that is how the app updates this same video). '
            "Change only what the request needs. Keep every beat that doesn't need to change word for word, with the same "
            "picture text: the app keeps the drawn pictures of unchanged beats and has to redraw changed ones.\n\n"
            f"--- THE CURRENT SCRIPT ---\n{script}\n\n--- THE SCRIPT FORMAT ---\n" + _explainer_format()
        )
    if d["format"] == "explainer":
        langs = {"en": "English only", "en+id": "English + Indonesian (fill every _id field)", "id": "Indonesian first, English too"}
        head += (
            f"Video: {b.get('topic') or '(suggest a strong topic for the channel)'}\n"
            f"Items in the list: {b.get('items') or 'you choose (8-15 is typical)'}\n"
            f"Languages: {langs.get(b.get('langs') or 'en+id', b.get('langs'))}\n"
            f"Length: about {b.get('minutes') or 10} minutes\n"
            + ("Intro: NONE. Leave \"intro\" out (or empty): the video starts straight at item #1.\n" if b.get("intro") == "none"
               else "Intro: a 5-15 second hook before #1 (the most surprising item, or a question).\n" if b.get("intro") == "hook" else "")
            + (f"Notes from the creator: {b['notes']}\n" if b.get("notes") else "")
        )
        return head + "\n--- THE SCRIPT FORMAT (write exactly this JSON shape) ---\n" + _explainer_format()
    # cinematic: the app sends the full pack prompt (same text as "Copy prompt")
    extra = ""
    if b.get("voice"):
        extra += f'Use voice id "{b["voice"]}"' + (f' at rate "{b["rate"]}"' if b.get("rate") else "") + ".\n"
    if b.get("look"):
        extra += f"Use this look (keep these values): {json.dumps(b['look'], ensure_ascii=False)}\n"
    if b.get("spoilers"):
        extra += {"full": "Spoilers: tell the full story, ending included.\n",
                  "half": "Spoilers: tell only the first half and end on a hook that makes people watch the film.\n",
                  "none": "Spoilers: none, set up the premise and stop before any twist.\n"}.get(b["spoilers"], "")
    if b.get("notes"):
        extra += f"Notes from the creator: {b['notes']}\n"
    return head + extra + "\n" + (d.get("format_prompt") or "")


def _answers_text(d: dict[str, Any]) -> str:
    lines = []
    for q in d.get("questions") or []:
        a = d["answers"].get(q["id"])
        if isinstance(a, list):
            a = ", ".join(a)
        lines.append(f"- {q['question']}\n  → {a or '(no preference: your call)'}")
    for k, v in d["answers"].items():  # free-form extras ("anything else")
        if k == "_notes" and v:
            lines.append(f"- Anything else:\n  → {v}")
    return "\n".join(lines)


WRITE_RULES = (
    "Output ONLY the JSON (no commentary, no code fences). It must be complete and valid: every bracket closed, "
    "no comments, no trailing commas."
)


def extract_json(text: str) -> str:
    t = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if m:
        t = m.group(1).strip()
    starts = [i for i in (t.find("{"), t.find("[")) if i >= 0]
    if not starts:
        raise WriterError("Claude's answer had no JSON in it")
    s = min(starts)
    e = max(t.rfind("}"), t.rfind("]"))
    return t[s : e + 1]


def _import(d: dict[str, Any], text: str) -> dict[str, Any]:
    """Run the app's own importer; raises with its message when the pack is wrong."""
    if d["format"] == "cinematic":
        from app import cinematic as cin

        try:
            r = cin.import_story(text)
        except cin.StoryError as e:
            raise WriterError(str(e)) from e
        if d.get("channel_id"):
            cin.set_channel(r["id"], d["channel_id"])
        return {"id": r["id"], "title": r["title"], "url": f"/cinematic/{r['id']}"}
    from app import explainer as ex
    from app.db import session_scope
    from app.models import ExplainerProject

    if d.get("rewrite_of"):  # whatever Claude did to the title, it must land on this same video
        title, _ = _current_script(d["rewrite_of"])
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise WriterError(f"Not valid JSON: {e}") from e
        if isinstance(data, list) and len(data) == 1:
            data = data[0]
        if not isinstance(data, dict):
            raise WriterError("A rewrite must be one script (one JSON object)")
        data["video_title"] = title
        text = json.dumps(data, ensure_ascii=False)
    try:
        res = ex.import_scripts(text, f"claude:{d['id']}")
    except Exception as e:  # noqa: BLE001 - the engine's message says what's wrong
        raise WriterError(str(e)) from e
    bad = [r for r in res if r.get("status") == "error"]
    if bad or not res:  # the importer reports problems in its results instead of raising
        raise WriterError("; ".join(str(r.get("error")) for r in bad)[:1500] or "No script in it")
    with session_scope() as db:
        for r in res:
            if r.get("id"):
                ep = db.get(ExplainerProject, r["id"]) or ExplainerProject(id=r["id"])
                if d.get("channel_id"):
                    ep.channel_id = d["channel_id"]
                db.add(ep)
    first = res[0] if res else {}
    return {"id": first.get("id"), "title": first.get("title") or first.get("video_title"), "url": f"/explainers/{first.get('id')}",
            "count": len(res)}


def _check_first_person(text: str) -> None:
    """A Cinematic story is narrated as "I" from start to finish: send slips back to Claude to fix."""
    from app import cinematic as cin

    try:
        story = json.loads(text)
    except json.JSONDecodeError:
        return  # the importer reports bad JSON itself
    if not isinstance(story, dict):
        return
    slips = cin.pov_problems(story)
    if slips:
        raise WriterError("the narration must stay in first person (\"I\") the whole way through. Rewrite these: "
                          + "; ".join(f"{x['where']}: {x['what']}" for x in slips[:12]))


# ---------------- jobs ----------------
def _failed(did: str, e: BaseException) -> None:
    d = load(did)
    if isinstance(e, JobCancelled):  # stopped: back to where it was, ready to try again
        d.update(status="questions" if d.get("questions") else "new", error=None)
    else:
        d.update(status="failed", error=str(e))
    save(d)


@handler("script.questions", queue="write")
def questions_job(ctx: JobContext, params: dict[str, Any]) -> dict[str, Any]:
    d = load(params["draft_id"])
    d.update(status="asking", error=None)
    save(d)
    try:
        ctx.progress(3, "Claude is reading your brief…")
        what = "a rewrite of an existing video" if d.get("rewrite_of") else "a new video"
        prompt = (
            f"Here is the brief for {what}. Do NOT write the script yet.\n"
            "First ask me the 3-6 questions whose answers would change the script the most (tone, audience, angle, "
            "what to include or leave out, ending, length, language…). Skip anything the brief already answers. "
            "Give 2-5 short options for each; mark allow_custom when my own answer makes sense.\n\n" + brief_text(d)
        )
        res = run_claude(ctx, prompt, system=SYSTEM, schema=QUESTION_SCHEMA, label="Claude is thinking of questions", end=95, timeout=300)
        qs = (res.get("structured_output") or {}).get("questions")
        if not qs:
            qs = json.loads(extract_json(res.get("result") or "{}")).get("questions") or []
        d = load(d["id"])
        d.update(session_id=res.get("session_id"), questions=qs, status="questions")
        save(d)
        return {"draft_id": d["id"], "questions": len(qs)}
    except BaseException as e:
        _failed(d["id"], e)
        raise


@handler("script.write", queue="write")
def write_job(ctx: JobContext, params: dict[str, Any]) -> dict[str, Any]:
    d = load(params["draft_id"])
    d.update(status="writing", error=None)
    save(d)
    try:
        session = d.get("session_id") if not d.get("skipped") else None
        if session and d.get("questions"):
            prompt = f"My answers:\n{_answers_text(d)}\n\nNow write the full pack using the brief, the format and these answers. {WRITE_RULES}"
        else:  # skipped questions (or the old session is gone): everything in one message
            extra = f"\n\nMy answers to your questions:\n{_answers_text(d)}" if d.get("answers") else ""
            prompt = f"Write the full pack for this brief now. {WRITE_RULES}\n\n{brief_text(d)}{extra}"
        ctx.progress(3, "Claude is writing the script…")
        try:
            res = run_claude(ctx, prompt, system=SYSTEM, resume=session, label="Claude is writing the script", end=80)
        except WriterError:
            if not session:
                raise
            # the saved session may be gone (other Mac, cleaned up): start over with everything in one message
            res = run_claude(ctx, f"Write the full pack for this brief now. {WRITE_RULES}\n\n{brief_text(d)}\n\nMy answers:\n{_answers_text(d)}",
                             system=SYSTEM, label="Claude is writing the script", end=80)
        session = res.get("session_id") or session
        last_err = ""
        for attempt in range(3):
            check_cancel()
            text = res.get("result") or ""
            try:
                ctx.progress(85, "Checking the script and importing it…")
                if d["format"] == "cinematic" and attempt < 2:
                    _check_first_person(extract_json(text))
                out = _import(d, extract_json(text))
                d = load(d["id"])
                d.update(status="done", project_id=out["id"], result=out, session_id=session)
                save(d)
                return {"draft_id": d["id"], **out}
            except (WriterError, ValueError) as e:
                last_err = str(e)
                if attempt == 2:
                    break
                ctx.progress(86, f"The app rejected it ({last_err[:80]}); Claude is fixing it…")
                res = run_claude(ctx, f"The app couldn't import that: {last_err}\nSend the corrected, complete JSON. {WRITE_RULES}",
                                 system=SYSTEM, resume=session, label="Claude is fixing the script", start=86, end=95)
                session = res.get("session_id") or session
        raise WriterError(f"The script still doesn't import: {last_err}")
    except BaseException as e:
        _failed(d["id"], e)
        raise
