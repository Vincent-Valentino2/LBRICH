# LBRich

Multi-channel content studio: a React + Vite frontend (`src/`) and a FastAPI backend (`backend/`).

```bash
pnpm install
pnpm dev      # frontend, proxies /api and /media to :8010
pnpm api      # backend on :8010 (see backend/README.md)
```

Content, Channels, Analytics, Image styles and lo-fi rendering run on the backend.
The short-video pages (Videos, Create, Editor, Planner, Niches) still keep their projects in
browser storage and aren't wired to the backend yet.

## Writing scripts with Claude

**Cinematic → New story → Claude writes it** and **Explainers → Write with Claude** run your installed Claude Code
CLI headless (your own Claude plan, no API key). Claude asks 3–6 questions about the brief first, then writes the
pack, and LBRich imports it (if the importer rejects it, Claude gets the error and fixes it). Claude runs with no
tools, no settings and in an empty folder: it can only write text. Drafts are kept in `backend/media/scripts/`.

One-time setup: `claude auth login` in Terminal (signing in to the Claude desktop app doesn't sign in the CLI).
Settings → Claude shows the status and the model to write with.

## Desktop app (Safari ▸ Add to Dock)

LBRich can run as its own Mac app window with its own Dock icon, using Safari's web apps (macOS 14+):

```bash
pnpm app      # builds the frontend and serves everything from http://localhost:8010 (no --reload)
```

1. Open http://localhost:8010 in Safari.
2. **File ▸ Add to Dock…** → name it *LBRich* → Add. The LBRich icon (`public/icons/`) appears in the Dock
   and in Launchpad/Applications; it opens in its own window without Safari's toolbar.
3. The backend must be running for the app to work (`pnpm app`, or `pnpm api` while developing).

`pnpm dev` + `pnpm api` still work exactly as before for development. Use `pnpm app` for everyday use:
without `--reload`, editing code can't restart the backend in the middle of a Flow job.
