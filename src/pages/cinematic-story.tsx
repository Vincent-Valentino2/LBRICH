import { useEffect, useRef, useState } from "react"
import { Link, useParams, useSearchParams, useNavigate } from "react-router-dom"
import {
  AlertTriangle, AudioLines, Clapperboard, Copy, Download, Film, Film as FilmIcon, ImageIcon, LibraryBig, Loader2,
  PenLine, RefreshCw, Sparkles, Type, Upload, Users, Wand2, ZoomIn,
} from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { StoryEditor } from "@/components/cinematic/story-editor"
import { FlowConnect, useFlowGate } from "@/components/accounts/flow-connect"
import { ChannelPicker } from "@/components/channels/channel-picker"
import { ProjectMenu } from "@/components/projects/project-bin"
import { api, useApi, useJob, type CinematicClip, type CinematicPicture, type CinematicShot, type CinematicStory } from "@/lib/api"
import { ACTS, friendlyWhere } from "@/lib/cinematic"
import { cn } from "@/lib/utils"
import { FlowHeader, FlowSteps } from "@/components/flow/flow-kit"

const CLIP_LABEL: Record<NonNullable<CinematicClip["source"]>, string> = {
  upload: "Clip: uploaded", effects: "Clip: effects", veo: "Clip: Veo", "push-in": "Clip: push-in", "push-in (Veo failed)": "Push-in (Veo failed)",
}
const CLIP_STYLE: Record<NonNullable<CinematicClip["source"]>, string> = {
  upload: "bg-violet-500/90 text-white", effects: "bg-sky-500/90 text-black", veo: "bg-emerald-500/90 text-black",
  "push-in": "bg-black/60 text-white", "push-in (Veo failed)": "bg-amber-500/90 text-black",
}

/** 83.4 -> "1:23" */
const fmt = (sec: number) => `${Math.floor(sec / 60)}:${String(Math.floor(sec % 60)).padStart(2, "0")}`

type StepId = "write" | "sheets" | "keyframes" | "clips" | "cut" | "final"
type Tab = "make" | "write"

export function CinematicStoryPage() {
  const { id = "" } = useParams()
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const story = useApi(() => api.cinematic(id), [id])
  const channels = useApi(() => api.channels(), [])
  const [jobId, setJobId] = useState<string>()
  const [jobStep, setJobStep] = useState<StepId>()
  const [open, setOpen] = useState<CinematicPicture | null>(null)
  const flowGate = useFlowGate()
  const tab: Tab = params.get("tab") === "write" ? "write" : "make"
  const setTab = (t: Tab) => setParams(t === "write" ? { tab: "write" } : {}, { replace: true })

  const job = useJob(jobId, (j) => {
    setJobId(undefined)
    setJobStep(undefined)
    story.refresh()
    if (j.status === "done") toast.success(j.message)
    else toast.error(j.message || "That step failed", { duration: 12000 })
  })
  // Pick up a job that's still running after a reload or coming back to this page, instead of
  // showing nothing while Flow keeps drawing.
  useEffect(() => {
    let off = false
    api.projectJobs(`cinematic-${id}`).then((jobs) => {
      const live = jobs.find((j) => j.status === "queued" || j.status === "running")
      if (off || !live) return
      const step: Record<string, StepId> = { "cinematic.keyframes": "keyframes", "cinematic.clips": "clips", "cinematic.cut": "cut", "cinematic.final": "final" }
      setJobId((cur) => cur ?? live.id)
      setJobStep((cur) => cur ?? step[live.type])
    }).catch(() => { /* older backend without project jobs: nothing to resume */ })
    return () => { off = true }
  }, [id])
  // Pictures land one by one: refresh the storyboard every 5% and when the window comes back to the front
  useEffect(() => {
    if (!jobId) return
    const back = () => document.visibilityState === "visible" && story.refresh()
    document.addEventListener("visibilitychange", back)
    return () => document.removeEventListener("visibilitychange", back)
  }, [jobId]) // eslint-disable-line react-hooks/exhaustive-deps
  const tick = job ? Math.floor(job.progress / 5) : -1
  useEffect(() => {
    if (tick > 0) story.refresh()
  }, [tick]) // eslint-disable-line react-hooks/exhaustive-deps

  const run = async (step: StepId, start: () => Promise<{ id: string }>, what: string) => {
    try {
      const j = await start()
      setJobId(j.id)
      setJobStep(step)
      toast(what)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  const draw = async (keys: string[] | null, missing_only: boolean, what: string, step: StepId = "keyframes") => {
    if (!(await flowGate.ensure(`Drawing ${what}`))) return
    run(step, () => api.drawCinematic(id, { keys, missing_only }), `Drawing ${what} in Flow`)
  }
  const clips = async (keys: string[] | null, veo: boolean, missing_only: boolean, what: string) => {
    if (veo && !(await flowGate.ensure(`Making ${what} with Veo`))) return
    run("clips", () => api.makeCinematicClips(id, { keys, veo, missing_only }), veo ? `Making ${what}: Veo for moving shots, free for the rest` : `Making ${what} free (effects + camera moves)`)
  }
  const cut = (force_voice: boolean) =>
    run("cut", () => api.makeCinematicCut(id, force_voice), force_voice ? "Reading the narration again, then cutting" : "Narrating and cutting (the first read takes about 2 minutes)")
  const finalEdit = () => run("final", () => api.makeCinematicFinal(id), "Final edit: sound, grade, subtitles, shorts and thumbnail (a few minutes)")

  const s = story.data
  if (story.error) return <p className="text-sm text-destructive">{story.error}</p>
  if (!s) return <Loader2 className="animate-spin text-muted-foreground" />

  const busy = !!jobId

  return (
    <>
      <FlowHeader
        format="cinematic"
        back="/cinematic"
        title={s.title}
        meta={<>
          {s.subtitle}
          {s.film?.title && <> · {s.film.title}{s.film.year ? ` (${s.film.year})` : ""}{s.film.director ? `, ${s.film.director}` : ""}</>}
        </>}
        actions={<>
          <ChannelPicker channels={channels.data ?? null} value={s.channel_id ?? undefined} className="w-56"
            onChange={async (c) => {
              try {
                await api.setCinematicChannel(s.id, c?.id ?? null)
                story.refresh()
                toast.success(c ? `For ${c.name}. Its finished videos moved too` : "No channel")
              } catch (e) {
                toast.error((e as Error).message)
              }
            }} />
          <ProjectMenu format="cinematic" id={s.id} title={s.title} onChanged={() => navigate("/videos")} />
        </>}
        tabs={{
          value: tab,
          onChange: (v) => setTab(v as typeof tab),
          items: [
            { id: "make", label: "Make the video", icon: Clapperboard },
            { id: "write", label: "Write the story", icon: PenLine, dot: s.problems.length > 0 },
          ],
        }}
      />

      {tab === "write" ? (
        <StoryEditor id={s.id} pictures={s.pictures} problems={s.problems} onSaved={story.refresh} />
      ) : (
        <>
          <Steps s={s} busy={busy} job={job} jobStep={jobStep} onWrite={() => setTab("write")}
            draw={draw} clips={clips} cut={cut} finalEdit={finalEdit} />
          <Storyboard s={s} onOpen={setOpen} onWrite={() => setTab("write")} />
        </>
      )}

      {flowGate.dialog}
      <Dialog open={!!open} onOpenChange={(o) => !o && setOpen(null)}>
        <DialogContent className="sm:max-w-4xl">
          {open && (
            <>
              <DialogHeader>
                <DialogTitle>{open.label}</DialogTitle>
                <DialogDescription>{open.refs.length ? `Uses ${open.refs.join(", ")}` : open.group === "sheet" ? "Character sheet" : "No character sheets"}</DialogDescription>
              </DialogHeader>
              {s.clips[open.key]?.url ? (
                <video src={s.clips[open.key].url!} poster={open.url ?? undefined} controls autoPlay loop muted className="w-full rounded-md" />
              ) : open.url && <img src={open.url} alt="" className="w-full rounded-md" />}
              {s.clips[open.key]?.source && (
                <p className="text-xs text-muted-foreground">
                  Clip: {s.clips[open.key].source}{s.clips[open.key].error ? ` (${s.clips[open.key].error})` : ""}
                </p>
              )}
              {open.error && <p className="text-sm text-destructive">{open.error}</p>}
              <pre className="max-h-48 overflow-auto whitespace-pre-wrap rounded-md bg-muted p-3 text-xs">{open.prompt}</pre>
              {s.clips[open.key]?.fx.length > 0 && (
                <p className="text-xs text-muted-foreground"><Wand2 className="mr-1 inline size-3" />Made by the free effects engine: {s.clips[open.key].fx.join(", ")}</p>
              )}
              {s.clips[open.key]?.veo_prompt && (
                <WebAppHelper storyId={s.id} shot={open.key} keyframe={open.url} prompt={s.clips[open.key].veo_prompt!}
                  onUploaded={() => { story.refresh(); setOpen(null) }} />
              )}
              <DialogFooter>
                <p className="mr-auto self-center text-xs text-muted-foreground">
                  {open.group === "sheet" && open.url ? "Redrawing a sheet doesn't redraw the keyframes that use it. " : ""}
                  To change the picture, edit its description in Write the story, then redraw.
                </p>
                {s.clips[open.key] && open.url && (
                  <Button variant="outline" onClick={() => { clips([open.key], s.clips[open.key].plan === "veo", false, open.label); setOpen(null) }} disabled={busy}>
                    <Clapperboard /> {s.clips[open.key].url ? "Remake clip" : "Make clip"}
                  </Button>
                )}
                <Button onClick={() => { draw([open.key], false, open.label, open.group === "sheet" ? "sheets" : "keyframes"); setOpen(null) }} disabled={busy}>
                  <RefreshCw /> {open.url ? "Redraw" : "Draw"}
                </Button>
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>
    </>
  )
}

/** The six steps from story to finished video. The first one not done is open, with its one button. */
function Steps({ s, busy, job, jobStep, onWrite, draw, clips, cut, finalEdit }: {
  s: CinematicStory; busy: boolean; job: { progress: number; message: string } | null; jobStep?: StepId; onWrite: () => void
  draw: (keys: string[] | null, missing_only: boolean, what: string, step?: StepId) => void
  clips: (keys: string[] | null, veo: boolean, missing_only: boolean, what: string) => void
  cut: (force: boolean) => void; finalEdit: () => void
}) {
  const sheets = s.pictures.filter((p) => p.group === "sheet")
  const sheetsLeft = sheets.filter((p) => !p.url).length
  const frames = s.pictures.filter((p) => p.group !== "sheet")
  const framesLeft = frames.filter((p) => !p.url).length
  const clipsLeft = s.clip_counts.total - s.clip_counts.done
  const veoShots = Object.values(s.clips).filter((c) => !c.url && c.plan === "veo").length

  const done: Record<StepId, boolean> = {
    write: s.shot_total > 0 && s.problems.length === 0,
    sheets: sheetsLeft === 0,
    keyframes: frames.length > 0 && framesLeft === 0,
    clips: s.clip_counts.total > 0 && clipsLeft === 0,
    cut: !!s.cut,
    final: !!s.final,
  }
  const order: StepId[] = ["write", "sheets", "keyframes", "clips", "cut", "final"]
  const ready = (k: StepId) => order.slice(0, order.indexOf(k)).every((x) => done[x] || (x === "write" && s.shot_total > 0))

  const steps: { id: StepId; icon: typeof PenLine; title: string; status: string; body: React.ReactNode; actions: React.ReactNode }[] = [
    {
      id: "write", icon: PenLine, title: "Write the story",
      status: s.shot_total ? `${s.scenes.length} scenes · ${s.shot_total} shots${s.problems.length ? ` · ${s.problems.length} to fill in` : ""}` : "No scenes yet",
      body: s.problems.length ? (
        <ul className="list-inside list-disc text-xs text-muted-foreground">
          {s.problems.slice(0, 4).map((p, i) => <li key={i}><span className="font-medium text-foreground">{friendlyWhere(p.where, s)}</span> {p.what}</li>)}
          {s.problems.length > 4 && <li>and {s.problems.length - 4} more</li>}
        </ul>
      ) : <p className="text-xs text-muted-foreground">Cast, places, narration and a description for every shot.</p>,
      actions: <Button size="sm" variant={done.write ? "outline" : "default"} onClick={onWrite}><PenLine /> {done.write ? "Edit story" : "Open the editor"}</Button>,
    },
    {
      id: "sheets", icon: Users, title: "Draw the faces",
      status: sheets.length ? `${sheets.length - sheetsLeft}/${sheets.length} character sheets` : "No cast with a look yet",
      body: (
        <div className="space-y-2">
          <p className="text-xs text-muted-foreground">One reference sheet per person. Every keyframe that names them gets it attached, so faces stay the same.</p>
          {sheetsLeft > 0 && <FlowConnect className="max-w-2xl" why="Drawing uses your Google Flow account." />}
        </div>
      ),
      actions: sheetsLeft > 0 && <Button size="sm" disabled={busy} onClick={() => draw(sheets.map((p) => p.key), true, `${sheetsLeft} character sheets`, "sheets")}><Sparkles /> Draw {sheetsLeft} sheet{sheetsLeft === 1 ? "" : "s"}</Button>,
    },
    {
      id: "keyframes", icon: ImageIcon, title: "Draw the keyframes",
      status: `${frames.length - framesLeft}/${frames.length} pictures${s.counts.failed ? ` · ${s.counts.failed} failed` : ""}`,
      body: (
        <div className="space-y-2">
          <p className="text-xs text-muted-foreground">Flow draws one picture per shot, plus the thumbnail. Click any picture in the storyboard below to redraw it.</p>
          {framesLeft > 0 && <FlowConnect className="max-w-2xl" why="Drawing uses your Google Flow account." />}
        </div>
      ),
      actions: framesLeft > 0 && <Button size="sm" disabled={busy} onClick={() => draw(frames.filter((p) => !p.url).map((p) => p.key), true, `${framesLeft} pictures`)}><Sparkles /> Draw {framesLeft} picture{framesLeft === 1 ? "" : "s"}</Button>,
    },
    {
      id: "clips", icon: Clapperboard, title: "Bring them to life",
      status: `${s.clip_counts.done}/${s.clip_counts.total} clips · ${s.clip_counts.fx} effects · ${s.clip_counts.veo} Veo${s.clip_counts.upload ? ` · ${s.clip_counts.upload} uploaded` : ""}`,
      body: (
        <p className="text-xs text-muted-foreground">
          <b className="text-foreground">Free:</b> shots with effects get flame, smoke, rain or flicker; the rest get a slow camera move.{" "}
          <b className="text-foreground">Veo</b> animates the {veoShots || "moving"} moving shots in Flow (needs video credits; falls back to free).
          Or open any moving shot below and make it in a free web app, then upload it.
        </p>
      ),
      actions: clipsLeft > 0 && (
        <>
          <Button size="sm" disabled={busy} onClick={() => clips(null, false, true, `${clipsLeft} clips`)}><ZoomIn /> Make {clipsLeft} free</Button>
          <Button size="sm" variant="outline" disabled={busy} onClick={() => clips(null, true, true, `${clipsLeft} clips`)}><Film /> Use Veo</Button>
        </>
      ),
    },
    {
      id: "cut", icon: AudioLines, title: "Narrate and cut",
      status: s.cut ? `${fmt(s.cut.duration)} · ${s.cut.voice}` : "Not cut yet",
      body: (
        <div className="space-y-2">
          <p className="text-xs text-muted-foreground">
            The narrator reads the script, the pauses go in, and each shot cuts on its cue word. The rough cut is for checking timing (no sound
            design yet). Re-cut after changing clips; re-read after changing words or the voice.
          </p>
          {s.cut?.rough_url && <video key={s.cut.rough_url} src={s.cut.rough_url} controls preload="metadata" className="w-full max-w-3xl rounded-md bg-black" />}
        </div>
      ),
      actions: (
        <>
          {s.cut && <Button size="sm" variant="outline" disabled={busy} onClick={() => cut(true)}><RefreshCw /> Re-read narration</Button>}
          <Button size="sm" variant={s.cut ? "outline" : "default"} disabled={busy || !ready("cut")} onClick={() => cut(false)}><Clapperboard /> {s.cut ? "Re-cut" : "Make rough cut"}</Button>
        </>
      ),
    },
    {
      id: "final", icon: FilmIcon, title: "Final edit",
      status: s.final ? `Done · ${s.final.shorts.length} shorts` : "Not made yet",
      body: (
        <div className="space-y-3">
          <p className="text-xs text-muted-foreground">
            Room tones, shot sounds, drone and end piano ducked under the voice; the grade, grain, cinema bars and subtitles; then the shorts and
            thumbnail. Everything lands in Finished videos.
          </p>
          {s.final && (
            <>
              <video key={s.final.video_url} src={s.final.video_url} controls preload="metadata" className="w-full max-w-3xl rounded-md bg-black" />
              <div className="flex flex-wrap items-start gap-4">
                {s.final.thumbnail_url && (
                  <figure className="space-y-1">
                    <img src={s.final.thumbnail_url} alt="Thumbnail" className="h-36 rounded-md" />
                    <figcaption className="text-xs text-muted-foreground">Thumbnail</figcaption>
                  </figure>
                )}
                {s.final.shorts.map((sh) => (
                  <figure key={sh.id} className="space-y-1">
                    <video src={sh.url} controls preload="metadata" className="h-64 rounded-md bg-black" />
                    <figcaption className="max-w-36 text-xs text-muted-foreground">{sh.title ?? sh.id}</figcaption>
                  </figure>
                ))}
              </div>
              {s.final.srt_url && <a href={s.final.srt_url} download className="text-xs underline">Download subtitles (.srt)</a>}
            </>
          )}
        </div>
      ),
      actions: (
        <>
          {s.final && <Button size="sm" variant="outline" asChild><Link to="/content"><LibraryBig /> Finished videos</Link></Button>}
          <Button size="sm" variant={s.final ? "outline" : "default"} disabled={busy || !s.cut} onClick={finalEdit}><FilmIcon /> {s.final ? "Render again" : "Make final edit"}</Button>
        </>
      ),
    },
  ]

  return (
    <FlowSteps
      title="Make the video"
      running={jobStep && job ? jobStep : undefined}
      job={job}
      steps={steps.map((st) => ({ ...st, done: done[st.id], locked: !done[st.id] && !ready(st.id) && st.id !== "write" }))}
    />
  )
}

/** Every character sheet and every shot, scene by scene. */
function Storyboard({ s, onOpen, onWrite }: { s: CinematicStory; onOpen: (p: CinematicPicture) => void; onWrite: () => void }) {
  const pic = Object.fromEntries(s.pictures.map((p) => [p.key, p]))
  const sheets = s.pictures.filter((p) => p.group === "sheet")
  const thumb = s.pictures.find((p) => p.group === "thumbnail")
  if (!s.scenes.length) {
    return (
      <Card className="items-center gap-3 p-10 text-center text-sm text-muted-foreground">
        The storyboard fills in as you write scenes and shots.
        <Button onClick={onWrite}><PenLine /> Write the story</Button>
      </Card>
    )
  }
  return (
    <>
      <div className="mb-3 flex items-end justify-between">
        <h2 className="text-lg font-semibold">Storyboard</h2>
        <p className="text-xs text-muted-foreground">Click a picture to see its prompt, redraw it, or make its clip. Hover a clip to play it.</p>
      </div>
      {(sheets.length > 0 || thumb) && (
        <section className="mb-6 space-y-2">
          <h3 className="text-sm font-medium text-muted-foreground">Cast & thumbnail</h3>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
            {sheets.map((p) => <Tile key={p.key} p={p} onOpen={onOpen} caption={p.label} />)}
            {thumb && <Tile p={thumb} onOpen={onOpen} caption="Thumbnail" />}
          </div>
        </section>
      )}
      <div className="space-y-4">
        {s.scenes.map((sc) => (
          <Card key={sc.id} className="gap-3 py-4">
            <div className="space-y-1.5 px-4">
              <div className="flex flex-wrap items-baseline gap-2">
                <span className="font-mono text-xs text-muted-foreground">{sc.id}</span>
                <span className="rounded bg-muted px-1.5 py-0.5 text-[11px]">{ACTS[sc.act ?? 0] ?? `Act ${sc.act}`}</span>
                {sc.name && sc.name !== ACTS[sc.act ?? 0] && <span className="font-medium">{sc.name}</span>}
                {s.cut?.scenes[sc.id] && <span className="ml-auto text-xs tabular-nums text-muted-foreground">{fmt(s.cut.scenes[sc.id][0])}–{fmt(s.cut.scenes[sc.id][1])}</span>}
              </div>
              {sc.lines.length > 0 ? (
                <div className="space-y-0.5 text-sm text-muted-foreground">{sc.lines.map((l, i) => <p key={i}>{l}</p>)}</div>
              ) : (
                <p className="text-sm italic text-muted-foreground">No narration: sound only.</p>
              )}
            </div>
            <div className="grid gap-3 px-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
              {sc.shots.map((sh) => pic[sh.id] ? (
                <Tile key={sh.id} p={pic[sh.id]} shot={sh} clip={s.clips[sh.id]} onOpen={onOpen}
                  caption={`${sh.id}${s.cut?.timing[sh.id] ? ` · ${fmt(s.cut.timing[sh.id][0])}, ${s.cut.timing[sh.id][1].toFixed(1)}s` : ""} · ${sh.frame ?? ""}`} />
              ) : (
                <Placeholder key={sh.id} shot={sh} timing={s.cut?.timing[sh.id]} />
              ))}
            </div>
          </Card>
        ))}
      </div>
    </>
  )
}

function Tile({ p, shot, clip, caption, onOpen }: { p: CinematicPicture; shot?: CinematicShot; clip?: CinematicClip; caption: string; onOpen: (p: CinematicPicture) => void }) {
  return (
    <button type="button" onClick={() => onOpen(p)} className="group space-y-1 text-left">
      <div className={cn("relative flex aspect-video items-center justify-center overflow-hidden rounded-md border bg-neutral-900 text-neutral-500",
        p.error && !p.url && "border-destructive/60")}>
        {clip?.url ? (
          <video
            src={clip.url} poster={p.url ?? undefined} muted loop playsInline preload="none" className="size-full object-cover"
            onMouseEnter={(e) => e.currentTarget.play()} onMouseLeave={(e) => { e.currentTarget.pause(); e.currentTarget.currentTime = 0 }}
          />
        ) : p.url ? <img src={p.url} alt="" className="size-full object-cover transition-transform group-hover:scale-[1.03]" /> :
          p.error ? <AlertTriangle className="size-5 text-destructive" /> : <ImageIcon className="size-5" />}
        {shot?.kind === "video" && (
          <span className="absolute left-1.5 top-1.5 inline-flex items-center gap-1 rounded bg-black/60 px-1.5 py-0.5 text-[10px] text-white">
            {clip?.plan === "effects" ? <><Wand2 className="size-3" /> Effects</> : <><Film className="size-3" /> Veo</>}
          </span>
        )}
        {clip?.url && (
          <span className={cn("absolute bottom-1.5 left-1.5 rounded px-1.5 py-0.5 text-[10px]",
            CLIP_STYLE[clip.source ?? "push-in"])}>
            {CLIP_LABEL[clip.source ?? "push-in"]}
          </span>
        )}
        {p.stale && <span className="absolute right-1.5 top-1.5 rounded bg-amber-500/90 px-1.5 py-0.5 text-[10px] text-black">Prompt changed</span>}
      </div>
      <div className="line-clamp-1 text-xs text-muted-foreground">{caption}</div>
      {shot && (shot.motion || shot.move) && <div className="line-clamp-2 text-[11px] text-muted-foreground/80">{shot.motion ?? `Still: ${shot.move}`}</div>}
    </button>
  )
}

function Placeholder({ shot, timing }: { shot: CinematicShot; timing?: [number, number] }) {
  return (
    <div className="space-y-1">
      <div className="flex aspect-video items-center justify-center rounded-md border bg-black p-2 text-center text-[11px] whitespace-pre-line text-neutral-400">
        {shot.text ? <span className="inline-flex items-center gap-1"><Type className="size-3 shrink-0" />{shot.text}</span>
          : shot.kind === "video" || shot.kind === "still" ? <span className="text-amber-400">Needs a picture description</span> : "Black"}
      </div>
      <div className="text-xs text-muted-foreground">{shot.id} · {shot.kind}{timing ? ` · ${fmt(timing[0])}, ${timing[1].toFixed(1)}s` : shot.dur ? ` · ${shot.dur}s` : ""}</div>
    </div>
  )
}

/** Make the clip by hand in a free web app (Kling, Hailuo, Pika…), then upload it here. */
function WebAppHelper({ storyId, shot, keyframe, prompt, onUploaded }: {
  storyId: string; shot: string; keyframe: string | null; prompt: string; onUploaded: () => void
}) {
  const fileRef = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  return (
    <div className="space-y-2 rounded-md border p-3">
      <div className="text-xs font-medium">Or make it in a free web app</div>
      <p className="text-[11px] text-muted-foreground">
        In any image-to-video app's free tier: use this keyframe as the start image, paste the motion prompt, download the clip, upload it here.
        Uploaded clips are kept by later runs. Check the app's terms and watermark before publishing.
      </p>
      <pre className="max-h-24 overflow-auto whitespace-pre-wrap rounded bg-muted p-2 text-[11px]">{prompt}</pre>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="outline" onClick={() => { navigator.clipboard?.writeText(prompt); toast.success("Motion prompt copied") }}>
          <Copy /> Copy prompt
        </Button>
        {keyframe && (
          <Button size="sm" variant="outline" asChild><a href={keyframe} download={`${shot}.png`}><Download /> Keyframe</a></Button>
        )}
        <Button size="sm" variant="outline" disabled={busy} onClick={() => fileRef.current?.click()}>
          {busy ? <Loader2 className="animate-spin" /> : <Upload />} Upload clip
        </Button>
        <input
          ref={fileRef} type="file" accept="video/*,.mp4,.mov,.webm,.m4v,.mkv" hidden
          onChange={async (e) => {
            const f = e.target.files?.[0]
            e.target.value = ""
            if (!f) return
            setBusy(true)
            try {
              const r = await api.uploadCinematicClip(storyId, shot, f)
              toast.success(`Clip for ${shot} saved (${r.seconds}s)`)
              onUploaded()
            } catch (err) {
              toast.error((err as Error).message, { duration: 12000 })
            } finally {
              setBusy(false)
            }
          }}
        />
      </div>
    </div>
  )
}
