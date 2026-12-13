# LBRich backend (FastAPI)

```bash
cd backend
uv sync
uv run playwright install chromium   # only needed if you don't use installed Google Chrome
uv run uvicorn app.main:app --port 8010 --reload --reload-dir app
```

From the repo root: `pnpm api`. The Vite dev server proxies `/api` and `/media` to port 8010.
API docs: http://localhost:8010/docs

## Pieces

| Path | What |
|---|---|
| `app/providers/flow.py` | **Google Flow** (primary image source) via Playwright + your real Chrome. Persistent profile in `.flow-profile/` — sign in once yourself via “Open Flow”. |
| `app/providers/flow_selectors.py` | Where Flow's buttons are. Tune after `GET /api/flow/inspect` when Flow's UI changes. |
| `app/providers/local_image.py` | Placeholder scene images (no AI) so renders work without Flow. |
| `app/styles_seed.py` | Built-in image styles (`{subject}` templates). Custom styles live in the DB. |
| `app/audio/lofi_synth.py` | Procedural lo-fi music generator (numpy/scipy, no GPU). Swap point for MusicGen / Stable Audio / ACE-Step. |
| `app/audio/ambience.py` | Seamless ambience loops: rain, vinyl, fireplace, café, waves, night, city. |
| `app/video/loop.py` | Seamless animated loop from a still (rain/snow/stars/fireflies/dust + gentle push-in). |
| `app/video/ffmpeg.py` | Concat + ambience mix + loudnorm (−14 LUFS), loop muxing without re-encode. |
| `app/pipelines/lofi.py` | `lofi.render` job: tracks → ambience → loop → mix → MP4 + thumbnail. |
| `app/jobs.py` | In-process job queues (`media`, `browser`). Maps onto Celery queues later. |

Data: SQLite `lbrich.db`; files in `media/projects/<projectId>/`.
