import { useEffect, useMemo, useState } from "react"
import { Link } from "react-router-dom"
import { ArrowLeft, Check, ChevronDown, FlaskConical, Loader2, Plus, RefreshCw, Star } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Progress } from "@/components/ui/progress"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { ChannelPicker } from "@/components/channels/channel-picker"
import { api, useApi, useJob, type Channel, type LabRun, type LabStyle } from "@/lib/api"
import { cn } from "@/lib/utils"

export function StyleLabPage() {
  const defaults = useApi(() => api.labDefaults(), [])
  const runs = useApi(() => api.labRuns(), [])
  const channels = useApi(() => api.channels(), [])
  const [styles, setStyles] = useState<(LabStyle & { on: boolean; open?: boolean })[]>([])
  const [samples, setSamples] = useState("")
  const [runId, setRunId] = useState<string>()
  const [jobId, setJobId] = useState<string>()
  const [keep, setKeep] = useState<LabStyle | null>(null)
  const [model, setModel] = useState("Nano Banana 2 Lite")

  useEffect(() => {
    if (defaults.data && !styles.length) {
      setStyles(defaults.data.styles.map((s) => ({ ...s, on: true })))
      setSamples(defaults.data.samples.join("\n"))
    }
  }, [defaults.data]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!runId && runs.data?.length) setRunId(runs.data[0].id)
  }, [runs.data, runId])

  const job = useJob(jobId, (j) => {
    setJobId(undefined)
    runs.refresh()
    if (j.status === "done") toast.success(j.message)
    else toast.error(j.message || "The style lab run failed", { duration: 12000 })
  })
  // refresh the grid while pictures come in
  const step = job ? Math.floor(job.progress / 8) : -1
  useEffect(() => {
    if (step > 0) runs.refresh()
  }, [step]) // eslint-disable-line react-hooks/exhaustive-deps

  const run = runs.data?.find((r) => r.id === runId) ?? null
  const chosen = styles.filter((s) => s.on)
  const sampleList = samples.split("\n").map((s) => s.trim()).filter(Boolean).slice(0, 6)

  const start = async () => {
    try {
      const r = await api.labStart(chosen.map(({ id, name, prompt }) => ({ id, name, prompt })), sampleList, model === "current" ? null : model)
      setRunId(r.run.id)
      setJobId(r.job.id)
      runs.refresh()
      toast(`Drawing ${chosen.length * sampleList.length} pictures in Flow (12 at a time)`)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  return (
    <>
      <div className="mb-5 flex items-center gap-3">
        <Button variant="ghost" size="icon" asChild aria-label="Back"><Link to="/explainers"><ArrowLeft /></Link></Button>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Style lab</h1>
          <p className="text-sm text-muted-foreground">Draw the same scenes in many styles, compare them side by side, keep the winners.</p>
        </div>
      </div>

      <div className="grid gap-5 xl:grid-cols-[380px_minmax(0,1fr)]">
        <Card className="h-fit">
          <CardHeader>
            <CardTitle className="text-base">New run</CardTitle>
            <CardDescription>{chosen.length} styles × {sampleList.length} scenes = {chosen.length * sampleList.length} pictures</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 px-4">
            <div className="space-y-1.5">
              <Label>Flow model</Label>
              <Select value={model} onValueChange={setModel}>
                <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>
                  {defaults.data?.models.map((m) => <SelectItem key={m} value={m}>🍌 {m}</SelectItem>)}
                  <SelectItem value="current">Whatever Flow has selected</SelectItem>
                </SelectContent>
              </Select>
              <p className="text-[11px] text-muted-foreground">Lighter models use fewer credits and hit limits later — fine for crude doodles.</p>
            </div>
            <div className="space-y-1.5">
              <Label>Scenes (one per line, up to 6)</Label>
              <Textarea value={samples} onChange={(e) => setSamples(e.target.value)} className="min-h-28 text-xs" />
            </div>
            <div className="space-y-1.5">
              <Label>Styles</Label>
              {styles.map((s, i) => (
                <div key={s.id} className="rounded-lg border">
                  <div className="flex items-center gap-2 p-2">
                    <Checkbox checked={s.on} onCheckedChange={(v) => setStyles(styles.map((x, j) => (j === i ? { ...x, on: !!v } : x)))} />
                    <span className="flex-1 text-sm">{s.name}</span>
                    <button type="button" aria-label="Edit style prompt" onClick={() => setStyles(styles.map((x, j) => (j === i ? { ...x, open: !x.open } : x)))}>
                      <ChevronDown className={cn("size-4 text-muted-foreground transition-transform", s.open && "rotate-180")} />
                    </button>
                  </div>
                  {s.open && (
                    <div className="space-y-1.5 border-t p-2">
                      <Input value={s.name} onChange={(e) => setStyles(styles.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} />
                      <Textarea value={s.prompt} onChange={(e) => setStyles(styles.map((x, j) => (j === i ? { ...x, prompt: e.target.value } : x)))} className="min-h-28 text-xs" />
                    </div>
                  )}
                </div>
              ))}
              <Button variant="outline" size="sm" onClick={() => setStyles([...styles, { id: `custom-${styles.length + 1}`, name: "My style", prompt: "", on: true, open: true }])}>
                <Plus /> Add your own style
              </Button>
            </div>
            <Button className="w-full" onClick={start} disabled={!!jobId || !chosen.length || !sampleList.length || chosen.some((s) => s.prompt.trim().length < 10)}>
              {jobId ? <Loader2 className="animate-spin" /> : <FlaskConical />} Draw in Flow
            </Button>
            {job && (
              <div className="space-y-1">
                <div className="flex justify-between text-xs text-muted-foreground"><span className="truncate">{job.message || "Starting…"}</span><span className="tabular-nums">{Math.round(job.progress)}%</span></div>
                <Progress value={job.progress} />
              </div>
            )}
          </CardContent>
        </Card>

        <div className="space-y-3">
          {runs.data && runs.data.length > 0 && (
            <div className="flex items-center gap-2">
              <Label className="text-xs">Run</Label>
              <Select value={runId} onValueChange={setRunId}>
                <SelectTrigger className="w-72"><SelectValue /></SelectTrigger>
                <SelectContent>
                  {runs.data.map((r) => (
                    <SelectItem key={r.id} value={r.id}>{new Date(r.created * 1000).toLocaleString()} · {r.styles.length} styles{r.model ? ` · ${r.model}` : ""}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          )}
          {!run && <Card className="items-center p-10 text-center text-sm text-muted-foreground">Start a run to compare styles.</Card>}
          {run && <Grid run={run} busy={!!jobId} onKeep={setKeep} onRedraw={async (sid) => setJobId((await api.labRedraw(run.id, [sid])).id)} />}
        </div>
      </div>

      <KeepDialog style={keep} channels={channels.data ?? []} onClose={() => setKeep(null)} />
    </>
  )
}

function Grid({ run, busy, onKeep, onRedraw }: { run: LabRun; busy: boolean; onKeep: (s: LabStyle) => void; onRedraw: (sid: string) => void }) {
  const [showPrompt, setShowPrompt] = useState<string | null>(null)
  const cols = useMemo(() => run.samples, [run.samples])
  return (
    <div className="space-y-3">
      {run.styles.map((s) => {
        const res = run.results[s.id] ?? {}
        return (
          <Card key={s.id} className="gap-2 py-3">
            <div className="flex flex-wrap items-center gap-2 px-3">
              <span className="font-medium">{s.name}</span>
              <button type="button" className="text-xs text-muted-foreground underline" onClick={() => setShowPrompt(showPrompt === s.id ? null : s.id)}>
                {showPrompt === s.id ? "hide prompt" : "prompt"}
              </button>
              <div className="flex-1" />
              <Button size="sm" variant="ghost" disabled={busy} onClick={() => onRedraw(s.id)}><RefreshCw /> Redraw</Button>
              <Button size="sm" onClick={() => onKeep(s)}><Star /> Keep</Button>
            </div>
            {showPrompt === s.id && <p className="mx-3 rounded-lg bg-muted p-2 text-xs text-muted-foreground">{s.prompt}</p>}
            <div className="grid grid-cols-2 gap-2 px-3 md:grid-cols-4">
              {cols.map((scene, i) => {
                const r = res[String(i)]
                return (
                  <div key={i} className="space-y-1">
                    <div className="aspect-square overflow-hidden rounded-lg border bg-white">
                      {r?.file ? (
                        <img src={`/media/${r.file}`} alt={scene} className="size-full object-contain" loading="lazy" />
                      ) : (
                        <div className="flex size-full items-center justify-center p-2 text-center text-[11px] text-muted-foreground">
                          {r?.error ?? (busy ? <Loader2 className="size-4 animate-spin" /> : "—")}
                        </div>
                      )}
                    </div>
                    <p className="line-clamp-2 text-[10px] text-muted-foreground">{scene}</p>
                  </div>
                )
              })}
            </div>
          </Card>
        )
      })}
    </div>
  )
}

function KeepDialog({ style, channels, onClose }: { style: LabStyle | null; channels: Channel[]; onClose: () => void }) {
  const [name, setName] = useState("")
  const [channel, setChannel] = useState<Channel | null>(null)
  useEffect(() => {
    if (style) setName(style.name)
  }, [style])
  return (
    <Dialog open={!!style} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Keep this style</DialogTitle>
          <DialogDescription>Saved to Image styles (category “Explainer”). Set it on a channel to use it for that channel's explainer pictures.</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1.5"><Label>Name</Label><Input value={name} onChange={(e) => setName(e.target.value)} /></div>
          <div className="space-y-1.5"><Label>Use on channel (optional)</Label><ChannelPicker channels={channels} value={channel?.id} onChange={setChannel} className="w-full" /></div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button
            disabled={!name.trim()}
            onClick={async () => {
              if (!style) return
              try {
                await api.saveExplainerStyle(name.trim(), style.prompt, channel?.id ?? null)
                toast.success(channel ? `Saved and set on ${channel.name}` : "Style saved")
                onClose()
              } catch (e) {
                toast.error((e as Error).message)
              }
            }}
          >
            <Check /> Save style
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
