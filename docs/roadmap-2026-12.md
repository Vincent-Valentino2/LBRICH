# LBRich roadmap — December 2026

Additive only: nothing existing is removed. Order = what saves you the most time first.

---

## 1. Delete videos / projects  *(small — 1 session)* — ✅ built

**Today:** you can delete content (with a Bin), channels, brands, styles and explainer projects (API only).
There is **no delete for cinematic stories or lo-fi projects**, and the Videos page has no delete button at all.

**Plan**
- Videos page + each project page: **⋯ menu → Move to Bin**, for all three formats (explainer, cinematic, lo-fi).
- Soft delete first (like content's Bin): the project is hidden, files stay. **Bin → Restore** or **Delete forever**.
- "Delete forever" shows what goes (pictures, clips, renders, its size on disk) and keeps anything already
  published on YouTube (only LBRich's copy goes).
- Refuse while a job for that project is running ("stop the job first").
- Backend: `DELETE /api/cinematic/{slug}`, `DELETE /api/projects/{id}` (lo-fi), plus `POST …/restore`;
  explainer's existing `DELETE /api/explainers/{pid}` gets the same Bin behaviour.

---

## 2. Write scripts with Claude inside the app  *(medium — 1–2 sessions)* — ✅ built 13 Dec (2 + 2b, plus "Rewrite with Claude" on explainer pages)

**Today:** "Copy prompt → paste into an AI chat → paste the JSON back" (explainers and cinematic).

**Plan:** the backend runs your installed Claude Code CLI headless, using your own Claude subscription
(no API key to manage):

```
claude -p "<brief>" --output-format json --json-schema <pack schema> --tools "" --model <chosen>
```

- `--json-schema` makes Claude return a pack that already matches LBRich's format: no broken JSON.
- `--tools ""` means it can only write text: no files touched, no commands run.
- Runs as a normal LBRich job (`script.write`, queue `media`) with progress, cancel and the result saved.
- Uses the same pack rules as your existing skills (*explainer-script-writer*, *movie-recap-script-pack*),
  moved into `backend/app/prompts/` so the app and the skills stay in step.
- Settings → **Claude**: shows whether the CLI is installed and signed in, and which model to use.

### 2b. Ask questions before writing  *(part of 2)*

Two steps, one Claude conversation (`--resume <session id>` keeps the context):

1. **Brief → questions.** Claude reads the brief (film / topic, channel, length, language) and returns
   3–6 questions as JSON: `{id, question, why, options[], allow_custom}`. Examples:
   - Cinematic: *How much of the ending to reveal? · Whose point of view? · Tone: eerie / tragic / thriller? ·
     Target length? · Any scenes that must be in?*
   - Explainer: *Audience level? · Serious or funny? · Which items must be included? · English, Indonesian or both?*
2. **Answers → pack.** LBRich shows the questions as a short form (buttons + "other"), you answer, then
   Claude writes the full pack in the same session.
- "Skip questions" button for when you already know what you want.
- Answers are saved with the project, so **Rewrite** later starts from the same choices.

Applies to: **Cinematic → New story**, **Explainers → New video**, and later lo-fi titles/descriptions.

---

## 3. Stronger analytics  *(large — 2–3 sessions)*

**Today:** daily views, watch minutes, average view time, likes/comments/shares, subscribers — per channel
and for your top 40 videos. Thumbnails show on the video page only.

### 3a. From the official YouTube Analytics API (no scraping)
| Add | What you get |
|---|---|
| **Thumbnails everywhere** | top videos list, tables, the Videos page, "best this week" |
| **Retention curve** (`audienceWatchRatio` by `elapsedVideoTimeRatio`) | where viewers drop off, per video, with the shot at that moment |
| **Avg % viewed** (`averageViewPercentage`) | compare videos of different lengths fairly |
| **Traffic sources** (`insightTrafficSourceType`) | Browse vs Suggested vs Search vs Shorts feed |
| **Search terms** (`insightTrafficSourceDetail` for YT_SEARCH) | what people typed to find you |
| **Subscribed vs not** | is it reaching new people |
| **Countries, devices, age/gender** | who watches |
| **Shorts vs long** split | which format grows the channel |
| **Revenue** (if monetised; needs the monetary scope) | RPM, estimated revenue per video |

### 3b. What only YouTube Studio shows
**Impressions** and **impressions click-through rate (CTR)** — the most useful thumbnail/title numbers — are not
in the public API. Option: read them from YouTube Studio in the Flow Chrome (same way Flow is driven), once a
day, read-only. Riskier (Studio's page can change, like Flow's did), so it's a separate, optional step
behind a switch.

### 3c. Make it useful, not just numbers
- **"What worked" summary** per channel: best hook, best length, best upload time, best thumbnail style.
- **Claude reads your analytics** (job from #2) and suggests the next 5 videos for each channel, with reasons.
- Per video: **retention curve with the storyboard under it** — see which shot loses people.

---

## 4. Other recommendations (found while fixing things this week)

| # | Feature | Why |
|---|---|---|
| 4.1 | **Job centre**: one page with every running/queued job, **Cancel**, **Retry failed** | jobs can't be stopped today (a stuck Flow job ran 20+ min); `cancelled` exists in the Flow drawer but nothing uses it |
| 4.2 | **Flow health panel**: Chrome connected?, signed in?, credits left, "Relaunch Flow Chrome" button | the last 3 failures were all Flow/Chrome state you couldn't see |
| 4.3 | **Start the backend automatically** (login item / launchd) | the Dock app only works while `pnpm app` runs in a terminal |
| 4.4 | **Storage manager**: size per project (media is 9.2 GB, 5.8 GB lo-fi), clean old renders / backups | pairs with #1 delete |
| 4.5 | **Flow credit log**: credits spent per project/video | know what each video cost |
| 4.6 | **Comments inbox**: new YouTube comments across channels, Claude drafts replies, you approve | engagement without opening Studio |
| 4.7 | **Shorts from long videos**: pick the 3 best 30–60 s moments (retention + script), reframe 9:16, captions | more uploads from work already done |
| 4.8 | **Auto captions + translations** on upload (EN/ID; `upload_captions` already exists) | reach Indonesian + English viewers |
| 4.9 | **Title & thumbnail variants**: 3 titles/thumbnails per video, track which one you used against CTR | feeds #3b |
| 4.10 | **Backups**: nightly copy of `lbrich.db` + story/state JSON (not media) | one file holds all your work |

---

## Suggested order

1. **#1 Delete + Bin** — quick win, you asked for it first.
2. **#4.1 Job centre + #4.2 Flow health** — stops the "stuck" problems for good.
3. **#2 + 2b Claude script writer with questions** — biggest time saver.
4. **#3a Analytics (API)** with thumbnails, retention, traffic sources.
5. **#4.3 Auto-start backend**, **#4.4 Storage**.
6. **#3c Claude suggestions**, then **#3b Studio CTR** (optional), then 4.6–4.10.
