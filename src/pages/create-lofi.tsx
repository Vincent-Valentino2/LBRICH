import { useEffect, useState } from "react"
import { Link, useSearchParams } from "react-router-dom"
import { Clapperboard, ExternalLink, LibraryBig, Music2, SlidersHorizontal, Sparkles, TriangleAlert } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { FlowActionBar, FlowHeader, FlowSection, FlowSteps, type FlowStep } from "@/components/flow/flow-kit"
import { ChannelPicker } from "@/components/channels/channel-picker"
import { generateTitle, MIX_LENGTHS, MOODS, moodById } from "@/lib/lofi"
import { uid } from "@/lib/generator"
import { api, useApi, useJob, type Channel, type LofiMakeInput } from "@/lib/api"
import { cn } from "@/lib/utils"

const ACTIVE_KEY = "lbrich:lofi-make"
const THEME_IDEAS = ["Tokyo night train", "library at closing time", "mountain cabin in snow", "seaside café", "rooftop at golden hour", "old bookstore"]

type Run = { make?: string; render?: string; contentId?: string; warnings?: string[]; error?: string }

/** Simple lo-fi: mood, theme, colour, format, length → one Generate button. */
export function CreateLofiPage() {
  const [params] = useSearchParams()
  const options = useApi(() => api.lofiOptions(), [])
  const channels = useApi(() => api.channels(), [])
  const lofiChannels = channels.data?.filter((c) => c.niche_id === "lofi") ?? null

  const [channel, setChannel] = useState<Channel | null>(null)
  const [moodId, setMoodId] = useState(params.get("mood") ?? "")
  const [theme, setTheme] = useState(params.get("theme") ?? "")
  const [paletteId, setPaletteId] = useState("amber")
  const [format, setFormat] = useState<LofiMakeInput["format"]>("person")
  const [minutes, setMinutes] = useState(60)
  const [run, setRun] = useState<Run | null>(() => {
    try {
      return JSON.parse(localStorage.getItem(ACTIVE_KEY) ?? "null")
    } catch {
      return null
    }
  })
  useEffect(() => {
    if (run && (run.make || run.render)) localStorage.setItem(ACTIVE_KEY, JSON.stringify(run))
    else localStorage.removeItem(ACTIVE_KEY)
  }, [run])

  const makeJob = useJob(run?.make, (j) => {
    if (j.status !== "done") return setRun({ error: j.message || "Making the mix failed" })
    const r = j.result as { render_job_id: string; warnings?: string[] }
    setRun({ render: r.render_job_id, warnings: r.warnings })
  })
  const renderJob = useJob(run?.render, (j) => {
    if (j.status !== "done") return setRun((cur) => ({ warnings: cur?.warnings, error: j.message || "Rendering failed" }))
    const contentId = (j.result as { content_id?: string }).content_id
    setRun((cur) => ({ warnings: cur?.warnings, contentId }))
    toast.success("Your lo-fi mix is ready")
  })

  const mood = moodId ? moodById(moodId) : null
  const palette = options.data?.palettes.find((p) => p.id === paletteId)
  const busy = !!(run?.make || run?.render)

  const generate = async () => {
    if (!mood) return
    const t = theme.trim()
    const short = t ? t.split(/\s+/).slice(0, 4).join(" ") : `${mood.name.split(" ")[0].toLowerCase()} lofi`
    const body: LofiMakeInput = {
      mood_id: mood.id,
      mood_name: mood.name,
      theme: t,
      palette_id: paletteId,
      format,
      minutes,
      bpm: Math.round((mood.bpm[0] + mood.bpm[1]) / 2),
      title: t ? `${t.toLowerCase()} ${mood.emoji} lofi beats to ${mood.id === "sleep" ? "sleep" : "study & relax"} to` : generateTitle(mood.id, minutes * 60),
      thumb_text: short,
      description: [
        `${mood.emoji} ${t ? `${t} — ` : ""}${mood.tagline.toLowerCase()}.`,
        "",
        `${minutes >= 60 ? `${minutes / 60} hour${minutes > 60 ? "s" : ""}` : `${minutes} minutes`} of ${mood.name.toLowerCase()} lofi. Put it on while you study, work, read or rest.`,
        "",
        "🎧 Tracklist",
        "",
        "🔔 Subscribe for a new mix every week.",
        "",
        mood.tags.map((x) => `#${x.replace(/\s+/g, "")}`).slice(0, 3).join(" "),
      ].join("\n"),
      tags: [...new Set([...mood.tags, ...(t ? [t.toLowerCase()] : []), ...(channel?.default_tags ?? [])])],
      ambience_id: (channel?.visual?.ambience_id as string) || mood.defaultAmbience,
      ambience_volume: typeof channel?.visual?.ambience_volume === "number" ? channel.visual.ambience_volume : 30,
      animation: (channel?.visual?.animation as string) || mood.defaultAnimation,
      channel_id: channel?.id ?? null,
    }
    try {
      const job = await api.makeLofi(`lofi-${uid()}`, body)
      setRun({ make: job.id })
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  if (run) return <RunView run={run} make={makeJob} render={renderJob} onReset={() => setRun(null)} />

  return (
    <div className="mx-auto max-w-4xl">
      <FlowHeader format="lofi" back="/videos?format=lofi" title="New mix"
        meta="Pick a mood, a theme and a colour. LBRich makes fresh music, the picture, the thumbnail and the video." />

      <div className="grid gap-4">
        <Section n={1} title="Channel">
          <ChannelPicker channels={lofiChannels} value={channel?.id} onChange={setChannel} className="w-72" />
        </Section>

        <Section n={2} title="Mood">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {[...MOODS]
              .sort((a, b) => Number(channel?.mood_ids.includes(b.id) ?? 0) - Number(channel?.mood_ids.includes(a.id) ?? 0))
              .map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setMoodId(m.id)}
                  className={cn(
                    "flex items-center gap-2.5 overflow-hidden rounded-xl border p-2.5 text-left transition-colors hover:bg-accent",
                    moodId === m.id && "border-primary ring-1 ring-primary",
                  )}
                >
                  <span className="flex size-9 shrink-0 items-center justify-center rounded-lg text-lg" style={{ background: `linear-gradient(135deg, ${m.colors[0]}, ${m.colors[2]})` }}>
                    {m.emoji}
                  </span>
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-medium">{m.name}</span>
                    <span className="block truncate text-[11px] text-muted-foreground">{m.bpm[0]}–{m.bpm[1]} BPM</span>
                  </span>
                </button>
              ))}
          </div>
        </Section>

        <Section n={3} title="Theme" hint="What the picture shows and what the music is inspired by. Leave empty to let the mood decide.">
          <Input value={theme} onChange={(e) => setTheme(e.target.value)} placeholder="e.g. Tokyo night train" maxLength={120} className="max-w-md" />
          <div className="mt-2 flex flex-wrap gap-1.5">
            {THEME_IDEAS.map((t) => (
              <button key={t} type="button" onClick={() => setTheme(t)} className="rounded-full border px-2.5 py-0.5 text-xs text-muted-foreground hover:bg-accent">
                {t}
              </button>
            ))}
          </div>
        </Section>

        <Section n={4} title="Colour">
          <div className="flex flex-wrap gap-2">
            {options.data?.palettes.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => setPaletteId(p.id)}
                className={cn("flex items-center gap-2 rounded-full border px-3 py-1.5 text-sm", paletteId === p.id && "border-primary ring-1 ring-primary")}
              >
                <span className="size-4 rounded-full border" style={{ background: p.hex }} /> {p.name}
              </button>
            ))}
          </div>
        </Section>

        <Section n={5} title="Picture">
          <div className="flex flex-wrap gap-2">
            {options.data?.formats.map((f) => (
              <Button key={f.id} size="sm" variant={format === f.id ? "default" : "outline"} onClick={() => setFormat(f.id)}>{f.name}</Button>
            ))}
          </div>
        </Section>

        <Section n={6} title="Length">
          <div className="flex flex-wrap gap-2">
            {MIX_LENGTHS.map((l) => (
              <Button key={l.minutes} size="sm" variant={minutes === l.minutes ? "default" : "outline"} onClick={() => setMinutes(l.minutes)}>{l.label}</Button>
            ))}
          </div>
        </Section>

        <FlowActionBar action={<Button size="lg" disabled={!mood || busy} onClick={generate}><Sparkles /> Generate mix</Button>}>
          {mood ? (
            <>
              <div className="font-medium">
                {mood.emoji} {mood.name}{theme.trim() && ` · ${theme.trim()}`} · {palette?.name} · {MIX_LENGTHS.find((l) => l.minutes === minutes)?.label}
              </div>
              <div className="text-xs text-muted-foreground">
                Uses library songs that were never in a mix first, then makes new ones in Flow Music. Takes a while for long mixes — you can leave this page.
              </div>
            </>
          ) : (
            <span className="text-muted-foreground">Pick a mood to start.</span>
          )}
        </FlowActionBar>
      </div>
    </div>
  )
}

function Section({ n, title, hint, children }: { n: number; title: string; hint?: string; children: React.ReactNode }) {
  return <FlowSection n={n} title={title} description={hint}>{children}</FlowSection>
}

function RunView({ run, make, render, onReset }: { run: Run; make: ReturnType<typeof useJob>; render: ReturnType<typeof useJob>; onReset: () => void }) {
  const musicDone = !run.make && (!!run.render || !!run.contentId)
  const steps: FlowStep[] = [
    { id: "settings", icon: SlidersHorizontal, title: "Pick the mix", status: "Done", done: true },
    {
      id: "make", icon: Music2, title: "Music & picture", done: musicDone,
      status: musicDone ? "Done" : run.make ? "Working…" : run.error ? "Stopped" : "Waiting",
      body: <p className="text-xs text-muted-foreground">Library songs that were never in a mix, then fresh ones from Flow Music; Flow draws the picture.</p>,
    },
    {
      id: "render", icon: Clapperboard, title: "Render video & thumbnail", done: !!run.contentId, locked: !musicDone && !run.render,
      status: run.contentId ? "Done" : run.render ? "Working…" : "Waiting",
      body: <p className="text-xs text-muted-foreground">The loop, the mix, the tracklist and the thumbnail are put together into the video.</p>,
    },
    {
      id: "done", icon: LibraryBig, title: "Finished video", done: !!run.contentId, locked: !run.contentId,
      status: run.contentId ? "In Finished videos" : "Not yet",
      body: <p className="text-xs text-muted-foreground">Review it, design the thumbnail, then schedule or upload it.</p>,
      actions: run.contentId && <Button size="sm" asChild><Link to={`/content?open=${run.contentId}`}><ExternalLink /> Open the finished video</Link></Button>,
    },
  ]
  const running = run.make ? "make" : run.render ? "render" : undefined
  const job = run.make ? make : run.render ? render : null
  return (
    <div className="mx-auto max-w-4xl">
      <FlowHeader format="lofi" back="/videos?format=lofi" title="Making your mix"
        meta="You can leave this page — it keeps going, and the video lands in Finished videos." />
      <div>
        <FlowSteps title="Make the video" steps={steps} running={running} job={job} />
        {run.warnings?.map((w) => (
          <p key={w} className="mb-2 flex gap-1.5 text-xs text-amber-600"><TriangleAlert className="size-3.5 shrink-0" /> {w}</p>
        ))}
        {run.error && <p className="mb-3 flex gap-1.5 text-sm text-destructive"><TriangleAlert className="size-4 shrink-0" /> {run.error}</p>}
        {(run.contentId || run.error) && <Button variant="outline" onClick={onReset}>Make another</Button>}
      </div>
    </div>
  )
}
