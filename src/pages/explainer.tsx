import { useEffect, useRef, useState } from "react"
import { Link, useParams } from "react-router-dom"
import { ProjectMenu } from "@/components/projects/project-bin"
import { AlertTriangle, Bot, FileText, Shapes, CheckCircle2, Clapperboard, ImagePlus, LayoutGrid, Lightbulb, Mic, Paintbrush, RefreshCw, RotateCcw, Sparkles, Trash2 } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { ChannelPicker } from "@/components/channels/channel-picker"
import { ThumbnailDesigner } from "@/components/explainer/thumbnail-designer"
import { ClaudeWriter } from "@/components/scripts/claude-writer"
import { PictureStyleField } from "@/components/explainer/picture-style"
import { VoiceSettingsButton } from "@/components/explainer/voice-settings"
import { Switch } from "@/components/ui/switch"
import { Textarea } from "@/components/ui/textarea"
import { api, useApi, useJob, type ExplainerBeat, type ExplainerProject } from "@/lib/api"
import { useNavigate } from "react-router-dom"
import { cn } from "@/lib/utils"
import { FlowHeader, FlowSteps, type FlowStep } from "@/components/flow/flow-kit"
import { ItemLayoutPanel, layoutSummary } from "@/components/explainer/item-layout"
import { FlowConnect } from "@/components/accounts/flow-connect"

export function ExplainerPage() {
  const { id = "" } = useParams()
  const nav = useNavigate()
  const proj = useApi(() => api.explainer(id), [id])
  const channels = useApi(() => api.channels(), [])
  const [jobId, setJobId] = useState<string>()
  const [confirmDel, setConfirmDel] = useState(false)
  const [rewrite, setRewrite] = useState(false)
  const [lang, setLang] = useState<"en" | "id">("en")
  const looks = useApi(() => api.explainerLooks(), [])
  const checks = useApi(() => api.explainerChecks(id), [id, proj.data?.updated])
  const p = proj.data

  // The last build that failed stays on screen with Retry until the next build starts.
  const [failed, setFailed] = useState<{ id: string; message: string } | null>(null)
  const job = useJob(jobId, (j) => {
    setJobId(undefined)
    proj.refresh()
    if (j.status === "done") toast.success(j.message || "Done")
    else if (j.status === "failed") setFailed({ id: j.id, message: j.message || "Build failed" })
    else toast(j.message || "Cancelled")
  })
  // After a reload (or coming back to this page), pick up a build that's still running, or show the
  // last one that failed, instead of a page that looks idle or stuck.
  useEffect(() => {
    let off = false
    api.projectJobs(`explainer-${id}`).then((jobs) => {
      if (off || !jobs.length) return
      const live = jobs.find((j) => j.status === "queued" || j.status === "running")
      if (live) {
        const step = (live.params?.steps as string[] | undefined)?.[0]
        setJobId((cur) => cur ?? live.id)
        setJobStep((cur) => cur ?? (step === "images" ? "pictures" : step))
      } else if (jobs[0].status === "failed") {
        setFailed((cur) => cur ?? { id: jobs[0].id, message: jobs[0].message || "Build failed" })
      }
    }).catch(() => { /* no project jobs: nothing to resume */ })
    return () => { off = true }
  }, [id])
  const retry = async () => {
    if (!failed) return
    try {
      const j = await api.retryJob(failed.id)
      setFailed(null)
      setJobId(j.id)
      const step = (j.params?.steps as string[] | undefined)?.[0]
      setJobStep(step === "images" ? "pictures" : step ?? "render")
      toast("Continuing from where it stopped")
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  const [jobStep, setJobStep] = useState<string>()
  const run = async (body: Parameters<typeof api.buildExplainer>[1], label: string, step = "render") => {
    try {
      setJobId((await api.buildExplainer(id, body)).id)
      setJobStep(step)
      setFailed(null)
      toast(label)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  const busy = !!jobId
  const outputs = p ? Object.entries(p.outputs).filter(([, o]) => o.kind !== "thumb" && (o.lang ?? "en") === lang) : []
  const longOut = outputs.find(([, o]) => o.kind === "long")?.[1]
  const shorts = outputs.filter(([, o]) => o.kind === "short")

  return (
    <>
      <FlowHeader
        format="explainer"
        back="/explainers"
        title={p?.title ?? "Explainer"}
        meta={p && <>{p.items} items · {p.beats} beats · {p.pictures}/{p.beats} pictures · {p.langs.map((l) => l.toUpperCase()).join(" + ")}</>}
        actions={<>
          {p && (
            <ChannelPicker
              channels={channels.data ?? null}
              value={p.channel_id ?? undefined}
              onChange={async (c) => { await api.patchExplainer(id, c?.id ?? null); proj.refresh() }}
              className="w-56"
            />
          )}
          {p && <ProjectMenu format="explainer" id={id} title={p.title} onChanged={() => nav("/videos")} />}
          <Button variant="ghost" size="icon" aria-label="Delete project" onClick={() => setConfirmDel(true)}><Trash2 /></Button>
        </>}
      />

      {p && (
        <RewriteDialog open={rewrite} id={id} channelId={p.channel_id ?? null} onClose={() => setRewrite(false)}
          onDone={() => { setRewrite(false); proj.refresh(); toast.success("Rewritten. Pictures of unchanged beats are kept; changed beats need drawing again", { duration: 10000 }) }} />
      )}
      {proj.error && <p className="text-sm text-destructive">{proj.error}</p>}
      {p && (
        <div className="space-y-5">
          {failed && !busy && (
            <div role="alert" className="flex gap-3 rounded-xl border border-destructive/40 bg-destructive/5 p-4 text-sm">
              <AlertTriangle className="mt-0.5 size-4 shrink-0 text-destructive" />
              <div className="min-w-0 flex-1 space-y-2">
                <div className="font-medium text-destructive">The last build stopped</div>
                <p className="whitespace-pre-line text-muted-foreground">{failed.message}</p>
                <div className="flex gap-2">
                  <Button size="sm" onClick={retry}><RotateCcw /> Retry</Button>
                  <Button size="sm" variant="ghost" onClick={() => setFailed(null)}>Dismiss</Button>
                </div>
              </div>
            </div>
          )}
          <ExplainerSteps p={p} busy={busy} job={job} jobStep={jobId ? jobStep : undefined} run={run} onRewrite={() => setRewrite(true)} onChanged={proj.refresh} />

          <div className="grid gap-4 lg:grid-cols-[1fr_1.4fr]">
            <Card>
              <CardHeader><CardTitle className="text-base">Look</CardTitle></CardHeader>
              <CardContent className="space-y-2 px-4">
                <Select
                  value={p.look}
                  disabled={!p.channel_id}
                  onValueChange={async (v) => {
                    try {
                      await api.setExplainerLook(p.channel_id!, v)
                      toast.success("Look saved for this channel — new pictures and renders use it")
                      proj.refresh()
                    } catch (e) {
                      toast.error((e as Error).message)
                    }
                  }}
                >
                  <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    {Object.entries(looks.data ?? {}).map(([k, v]) => <SelectItem key={k} value={k}>{v.split(" — ")[0]}</SelectItem>)}
                  </SelectContent>
                </Select>
                <p className="text-xs text-muted-foreground">
                  {p.channel_id ? (looks.data?.[p.look] ?? "") : "Pick a channel (top right) to set its look — each channel keeps its own."}
                </p>
                <p className="text-[11px] text-muted-foreground">Changing the look affects new pictures and the next render; redraw pictures to restyle existing ones.</p>
                <PictureStyleField channelId={p.channel_id ?? null} current={p.style ?? ""} onChanged={proj.refresh} />
                {p.shorts && p.shorts.items > 1 && (
                  <div className="flex items-center gap-2 rounded-lg border p-2">
                    <Switch id="every-short" checked={p.shorts.every} onCheckedChange={async (every) => {
                      try {
                        const s = await api.setExplainerShorts(id, every)
                        toast.success(every ? `A short for all ${s.items} items. Render to make the new ones` : `Back to the script's ${s.picked} picked short${s.picked === 1 ? "" : "s"}`, { duration: 8000 })
                        proj.refresh()
                      } catch (e) {
                        toast.error((e as Error).message)
                      }
                    }} />
                    <label htmlFor="every-short" className="flex-1 text-sm">
                      A short for every item
                      <span className="block text-xs text-muted-foreground">
                        {p.shorts.every ? `${p.shorts.items} shorts per language.${p.shorts.can_restore ? " Off = back to the script's picks" : ""}` : `Now ${p.shorts.picked} of ${p.shorts.items} items get a short (the script's picks)`}
                      </span>
                    </label>
                  </div>
                )}
                {p.intro && (p.intro.on || p.intro.can_restore) && (
                  <div className="flex items-center gap-2 rounded-lg border p-2">
                    <Switch id="intro" checked={p.intro.on} onCheckedChange={async (on) => {
                      try {
                        await api.setExplainerIntro(id, on)
                        toast.success(on ? "Intro is back. Make the voice again before rendering" : "Intro removed: the video starts at #1. Make the voice again before rendering", { duration: 8000 })
                        proj.refresh()
                      } catch (e) {
                        toast.error((e as Error).message)
                      }
                    }} />
                    <label htmlFor="intro" className="flex-1 text-sm">
                      Start with the intro
                      <span className="block text-xs text-muted-foreground">
                        {p.intro.on ? `${p.intro.words} words before #1. Off = start straight at #1` : "Off: starts straight at #1. Your intro is kept; switch on to bring it back"}
                      </span>
                    </label>
                  </div>
                )}
                <div className="space-y-1 pt-1">
                  <span className="text-xs font-medium">Flow model for pictures</span>
                  <Select
                    value={p.flow_model || "current"}
                    disabled={!p.channel_id}
                    onValueChange={async (v) => {
                      await api.setFlowModel(p.channel_id!, v === "current" ? "" : v)
                      toast.success("Flow model saved for this channel")
                      proj.refresh()
                    }}
                  >
                    <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      {["Nano Banana 2 Lite", "Nano Banana 2.1", "Nano Banana 3"].map((m) => <SelectItem key={m} value={m}>🍌 {m}</SelectItem>)}
                      <SelectItem value="current">Whatever Flow has selected</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle className="text-base">Best-practice check</CardTitle></CardHeader>
              <CardContent className="space-y-1.5 px-4 text-sm">
                {checks.data?.map((c, i) => (
                  <div key={i} className="flex gap-2">
                    {c.level === "good" ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-emerald-500" /> : c.level === "warn" ? <AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-500" /> : <Lightbulb className="mt-0.5 size-4 shrink-0 text-sky-500" />}
                    <span><b className="font-medium">{c.topic}:</b> <span className="text-muted-foreground">{c.message}</span></span>
                  </div>
                ))}
              </CardContent>
            </Card>
          </div>

          {(longOut || shorts.length > 0) && (
            <Card>
              <CardHeader className="flex flex-row items-center justify-between">
                <CardTitle className="text-base">Renders</CardTitle>
                <div className="flex gap-1">
                  {p.langs.map((l) => (
                    <Button key={l} size="sm" variant={lang === l ? "default" : "outline"} onClick={() => setLang(l as "en" | "id")}>{l.toUpperCase()}</Button>
                  ))}
                </div>
              </CardHeader>
              <CardContent className="grid gap-4 px-4 lg:grid-cols-[2fr_1fr]">
                {longOut?.url && (
                  <div className="space-y-1">
                    <video src={longOut.url} controls preload="metadata" className="w-full rounded-xl bg-black" />
                    <p className="text-xs text-muted-foreground">{longOut.draft ? "Draft (half size)" : "Final"} · {new Date(longOut.created).toLocaleString()}</p>
                  </div>
                )}
                <div className="flex gap-2 overflow-x-auto">
                  {shorts.map(([k, o]) => o.url && <video key={k} src={o.url} controls preload="metadata" className="aspect-[9/16] w-32 shrink-0 rounded-lg bg-black" />)}
                </div>
                {Object.keys(p.content_ids).length > 0 && (
                  <Button variant="outline" size="sm" asChild className="w-fit"><Link to="/content">Open in Finished videos →</Link></Button>
                )}
              </CardContent>
            </Card>
          )}

          <ThumbnailDesigner pid={id} langs={p.langs} version={p.updated} />

          {p.blocks.map((b) => (
            <Card key={b.id}>
              <CardHeader className="flex flex-row items-center gap-3">
                {/* icons off for this item (Item layout): no icon slot, it shows its own picture */}
                {b.wants_icon === false ? null : b.icon_url ? <img src={b.icon_url} alt="" className="h-14 w-auto max-w-20 shrink-0 rounded object-contain" /> : b.kind === "item" ? <div className="h-14 w-10 rounded bg-muted" /> : null}
                <div className="min-w-0">
                  <CardTitle className="text-base">{b.kind === "item" ? `#${b.number} ${b.name}` : b.name}</CardTitle>
                  {b.icon_error && b.wants_icon !== false && <p className="text-xs text-destructive">{b.icon_error}</p>}
                </div>
              </CardHeader>
              <CardContent className="grid gap-2 px-4 sm:grid-cols-2 xl:grid-cols-4">
                {b.beats.map((beat) => <BeatCard key={beat.key} pid={id} beat={beat} lang={lang} disabled={busy} onChanged={proj.refresh} onRedo={() => run({ steps: ["images"], keys: [beat.key], force: true }, "Redrawing in Flow")} />)}
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <Dialog open={confirmDel} onOpenChange={setConfirmDel}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete this project?</DialogTitle>
            <DialogDescription>The script, voice, pictures and renders of “{p?.title}” are permanently deleted. Videos already in Content stay. This can't be undone.</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirmDel(false)}>Cancel</Button>
            <Button variant="destructive" onClick={async () => { await api.deleteExplainer(id); nav("/explainers") }}><Trash2 /> Delete permanently</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}

function BeatCard({ pid, beat, lang, disabled, onChanged, onRedo }: { pid: string; beat: ExplainerBeat; lang: string; disabled: boolean; onChanged: () => void; onRedo: () => void }) {
  const fileRef = useRef<HTMLInputElement>(null)
  return (
    <div className="group space-y-1.5 rounded-xl border p-2">
      <div className={cn("relative aspect-video overflow-hidden rounded-lg", beat.image_url ? "bg-white" : "bg-muted")}>
        {beat.image_url ? <img src={beat.image_url} alt={beat.picture} className="size-full object-contain" loading="lazy" /> : (
          <div className="flex size-full items-center justify-center p-2 text-center text-[11px] text-muted-foreground">{beat.error ?? "No picture yet"}</div>
        )}
        {beat.text && <span className="absolute top-1 left-1 rounded bg-yellow-300 px-1 text-[10px] font-bold text-black">{beat.text}</span>}
        <div className="absolute right-1 bottom-1 hidden gap-1 group-hover:flex">
          <Button size="icon-sm" variant="secondary" disabled={disabled} title="Redraw in Flow" onClick={onRedo}><RefreshCw /></Button>
          <Button size="icon-sm" variant="secondary" title="Use your own picture" onClick={() => fileRef.current?.click()}><ImagePlus /></Button>
        </div>
        <input ref={fileRef} type="file" accept="image/*" hidden onChange={async (e) => {
          const f = e.target.files?.[0]
          e.target.value = ""
          if (!f) return
          try { await api.uploadExplainerPicture(pid, beat.key, f); onChanged() } catch (err) { toast.error((err as Error).message) }
        }} />
      </div>
      <p className="line-clamp-3 text-xs">{lang === "id" ? beat.say_id ?? beat.say : beat.say}</p>
      <p className="line-clamp-2 text-[11px] text-muted-foreground" title={beat.picture}>🎨 {beat.picture}</p>
    </div>
  )
}

const REWRITE_IDEAS = ["Stronger hook in the first 5 seconds", "Shorter and tighter", "Funnier", "Fix any wrong facts", "Add the Indonesian lines", "Better short hooks"]

/** Claude rewrites this video's script: same title, so unchanged beats keep their pictures. */
function RewriteDialog({ open, id, channelId, onClose, onDone }: { open: boolean; id: string; channelId: string | null; onClose: () => void; onDone: () => void }) {
  const key = `lbrich.writer.rewrite.${id}`
  const [text, setText] = useState(() => localStorage.getItem(`${key}.ask`) ?? "")
  const earlier = useApi(() => (open ? api.scriptEarlier(id) : Promise.resolve(null)), [id, open])
  const say = (v: string) => { setText(v); localStorage.setItem(`${key}.ask`, v) }
  const n = earlier.data ? Object.values(earlier.data.answers).filter((v) => (Array.isArray(v) ? v.length : v)).length : 0

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Rewrite with Claude</DialogTitle>
          <DialogDescription>
            Claude reads the current script and changes what you ask. The title stays the same, so beats that don't change keep their pictures and voice.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1.5">
            <div className="text-sm font-medium">What should change?</div>
            <Textarea className="min-h-20" value={text} onChange={(e) => say(e.target.value)}
              placeholder="e.g. the intro is slow, make item 3 funnier, swap item 7 for something more surprising" />
            <div className="flex flex-wrap gap-1.5">
              {REWRITE_IDEAS.map((x) => (
                <button key={x} type="button" className="rounded-full border px-2.5 py-0.5 text-xs hover:bg-accent"
                  onClick={() => say(text.trim() ? `${text.trim()}; ${x.toLowerCase()}` : x)}>+ {x}</button>
              ))}
            </div>
          </div>
          {n > 0 && <p className="text-xs text-muted-foreground">Claude also gets your {n} answer{n === 1 ? "" : "s"} from when it first wrote this video.</p>}
          <ClaudeWriter format="explainer" storageKey={key} ready startLabel="Ask me questions, then rewrite"
            onDone={() => { localStorage.removeItem(`${key}.ask`); setText(""); onDone() }}
            build={() => ({ channel_id: channelId, rewrite_of: id, brief: { instructions: text.trim(), earlier: earlier.data ?? undefined } })} />
        </div>
      </DialogContent>
    </Dialog>
  )
}

/** The five steps from script to finished video, in the same step list every format uses. */
function ExplainerSteps({ p, busy, job, jobStep, run, onRewrite, onChanged }: {
  p: ExplainerProject
  busy: boolean
  job: { progress: number; message: string } | null
  jobStep?: string
  run: (body: Parameters<typeof api.buildExplainer>[1], label: string, step?: string) => void
  onRewrite: () => void
  onChanged: () => void
}) {
  const st = p.status
  const items = st.items ?? p.items
  const icons = st.icons ?? 0
  const wanted = st.icons_wanted ?? items // items that get an icon (none when icons are off)
  const missing = st.images_missing?.length ?? Math.max(0, p.beats - p.pictures)
  const voices = Object.entries(st.voices ?? {})
  const voiceDone = !!st.voice && !!st.voice_current
  const finals = Object.values(p.outputs).filter((o) => o.kind === "long" && !o.draft)
  const finalLangs = new Set(finals.map((o) => o.lang ?? "en"))
  const rendered = p.langs.length > 0 && p.langs.every((l) => finalLangs.has(l))
  const drafts = Object.values(p.outputs).some((o) => o.kind === "long" && o.draft)

  const steps: FlowStep[] = [
    {
      id: "script", icon: FileText, title: "Script",
      status: `${items} items · ${p.beats} beats · ${p.langs.map((l) => l.toUpperCase()).join(" + ")}`,
      done: p.beats > 0,
      body: <p className="text-xs text-muted-foreground">Every item and every line the narrator reads. Edit lines below, or have Claude rewrite the whole script.</p>,
      actions: <Button size="sm" variant="outline" disabled={busy} onClick={onRewrite}><Bot /> Rewrite with Claude</Button>,
    },
    {
      id: "layout", icon: LayoutGrid, title: "Item layout",
      status: layoutSummary(p.layout),
      done: true, // a choice with a working default, never a blocker
      body: <ItemLayoutPanel p={p} disabled={busy} onChanged={onChanged} />,
    },
    // No step asks for icons when they're off: items show their own pictures instead
    ...(wanted > 0 ? [{
      id: "icons", icon: Shapes, title: "Item icons",
      status: `${Math.min(icons, wanted)}/${wanted} icons${wanted < items ? ` (of ${items} items)` : ""}`,
      done: icons >= wanted,
      body: <p className="text-xs text-muted-foreground">{wanted < items ? `A small picture for the ${wanted} items you picked. The others show their own picture.` : "A small picture for each numbered item, used in the list and the shorts."}</p>,
      actions: <Button size="sm" variant={icons >= wanted ? "outline" : "default"} disabled={busy} onClick={() => run({ steps: ["icons"] }, "Finding item pictures", "icons")}><RefreshCw /> {icons >= wanted ? "Find again" : "Find icons"}</Button>,
    } satisfies FlowStep] : []),
    {
      id: "pictures", icon: Paintbrush, title: "Draw the pictures",
      status: `${p.pictures}/${p.beats} pictures${missing ? ` · ${missing} to draw` : ""}`,
      done: p.beats > 0 && missing === 0,
      body: (
        <div className="space-y-2">
          <p className="text-xs text-muted-foreground">Flow draws one picture per beat in the channel's look. Click any picture below to redraw it.</p>
          {missing > 0 && <FlowConnect className="max-w-2xl" why="Drawing uses your Google Flow account." />}
        </div>
      ),
      actions: missing > 0 && <Button size="sm" disabled={busy} onClick={() => run({ steps: ["images"] }, "Drawing missing pictures in Flow", "pictures")}><Sparkles /> Draw {missing} picture{missing === 1 ? "" : "s"}</Button>,
    },
    {
      id: "voice", icon: Mic, title: "Voice",
      status: voices.length ? voices.map(([l, v]) => `${l.toUpperCase()} ${v.made ? (v.current ? "✓" : "outdated") : "—"}`).join(" · ") : st.voice ? "Made" : "Not made yet",
      done: voiceDone,
      body: <p className="text-xs text-muted-foreground">The narrator reads every line in each language. Make it again after changing words.</p>,
      actions: (
        <>
          <VoiceSettingsButton p={p} disabled={busy} onSaved={onChanged} />
          <Button size="sm" variant={voiceDone ? "outline" : "default"} disabled={busy} onClick={() => run({ steps: ["voice"] }, "Making the voice", "voice")}><Mic /> {st.voice ? "Make again" : "Make the voice"}</Button>
        </>
      ),
    },
    {
      id: "render", icon: Clapperboard, title: "Render",
      status: rendered ? `Done · ${finals.length} long video${finals.length === 1 ? "" : "s"}` : drafts ? "Draft made" : "Not rendered yet",
      done: rendered,
      body: (
        <div className="space-y-1">
          <p className="text-xs text-muted-foreground">A quick draft to check timing, then the final long video, the shorts and the thumbnail. Everything lands in Finished videos.</p>
          {p.status.blockers?.length > 0 && <p className="text-xs text-amber-600">Before the final render: {p.status.blockers.join(" · ")}</p>}
        </div>
      ),
      actions: <>
        <Button size="sm" variant="outline" disabled={busy} onClick={() => run({ steps: ["voice", "render"], draft: true }, "Rendering a quick draft", "render")}><Clapperboard /> Draft render</Button>
        <Button size="sm" variant={rendered ? "outline" : "default"} disabled={busy || (p.status.blockers?.length ?? 0) > 0} onClick={() => run({}, "Building everything", "render")}><Sparkles /> {rendered ? "Build again" : "Build & render"}</Button>
      </>,
    },
  ]
  return <FlowSteps title="Make the video" steps={steps} running={jobStep && job ? jobStep : undefined} job={job} />
}
