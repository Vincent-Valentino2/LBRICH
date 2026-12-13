import { useMemo, useRef, useState } from "react"
import { Check, ImagePlus, Loader2, Sparkles, Trash2, Wand2 } from "lucide-react"
import { toast } from "sonner"
import { FlowConnect } from "@/components/accounts/flow-connect"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { Progress } from "@/components/ui/progress"
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { api, useApi, useJob, type Asset } from "@/lib/api"
import { cn } from "@/lib/utils"

const SOURCE_LABEL: Record<Asset["source"], string> = {
  flow: "Flow",
  upload: "Upload",
  local: "Placeholder",
  synth: "Synth",
  ffmpeg: "Render",
}

export function ImagePanel({
  projectId,
  defaultSubject,
  defaultStyleId = "lofi-anime",
  aspectRatio = "16:9",
  palette,
  selectedId,
  onSelect,
  disabled,
}: {
  projectId: string
  defaultSubject: string
  defaultStyleId?: string
  aspectRatio?: "16:9" | "9:16" | "1:1"
  palette?: string
  selectedId?: string
  onSelect: (asset: Asset | null) => void
  disabled?: boolean
}) {
  const [subject, setSubject] = useState(defaultSubject)
  const [styleId, setStyleId] = useState(defaultStyleId)
  const [count, setCount] = useState("2")
  const [jobId, setJobId] = useState<string>()
  const [busy, setBusy] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)

  const styles = useApi(() => api.styles(), [])
  const images = useApi(() => api.assets(projectId, "image"), [projectId])

  const job = useJob(jobId, (j) => {
    setBusy(false)
    setJobId(undefined)
    images.refresh()
    if (j.status === "done") {
      const got = (j.result.assets as Asset[] | undefined) ?? []
      toast.success(`${got.length} image${got.length === 1 ? "" : "s"} added`)
      if (got[0] && !selectedId) onSelect(got[0])
    } else toast.error(j.message || "Image generation failed")
  })

  const grouped = useMemo(() => {
    const g: Record<string, NonNullable<typeof styles.data>> = {}
    for (const s of styles.data ?? []) (g[s.category] ??= []).push(s)
    return g
  }, [styles.data])
  const style = styles.data?.find((s) => s.id === styleId)
  const composed = style
    ? style.prompt_template.includes("{subject}")
      ? style.prompt_template.replace("{subject}", subject.trim())
      : `${subject.trim()}, ${style.prompt_template}`
    : subject

  const generate = async (provider: "flow" | "local") => {
    setBusy(true)
    try {
      const j = await api.generateImages(projectId, {
        subject,
        style_id: styleId,
        count: provider === "flow" ? Number(count) : 1,
        aspect_ratio: aspectRatio,
        provider,
        palette,
      })
      setJobId(j.id)
    } catch (e) {
      setBusy(false)
      toast.error((e as Error).message)
    }
  }

  const backendDown = styles.error && !styles.data

  if (backendDown) {
    return (
      <div className="rounded-xl border border-dashed p-4 text-sm text-muted-foreground">
        {styles.error}
        <pre className="mt-2 rounded-lg bg-muted p-2 text-xs">cd backend && uv run uvicorn app.main:app --port 8010</pre>
      </div>
    )
  }

  return (
    <fieldset disabled={disabled} className="space-y-4 disabled:opacity-60">
      <FlowConnect />

      <div className="space-y-2">
        <Label htmlFor="img-subject">Scene</Label>
        <Textarea id="img-subject" value={subject} onChange={(e) => setSubject(e.target.value)} className="min-h-16 text-sm" />
      </div>

      <div className="grid grid-cols-[1fr_5rem] gap-3">
        <div className="space-y-2">
          <Label>Style</Label>
          <Select value={styleId} onValueChange={setStyleId}>
            <SelectTrigger className="w-full"><SelectValue placeholder="Pick a style" /></SelectTrigger>
            <SelectContent>
              {Object.entries(grouped).map(([cat, list]) => (
                <SelectGroup key={cat}>
                  <SelectLabel>{cat}</SelectLabel>
                  {list.map((s) => <SelectItem key={s.id} value={s.id}>{s.name}</SelectItem>)}
                </SelectGroup>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-2">
          <Label>Count</Label>
          <Select value={count} onValueChange={setCount}>
            <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent>
              {["1", "2", "3", "4"].map((n) => <SelectItem key={n} value={n}>{n}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
      </div>
      <p className="rounded-lg bg-muted px-3 py-2 text-xs text-muted-foreground">
        <span className="font-medium text-foreground">Prompt sent to Flow:</span> {composed}
      </p>

      <div className="flex flex-wrap gap-2">
        <Button onClick={() => generate("flow")} disabled={busy || subject.trim().length < 3}>
          {busy ? <Loader2 className="animate-spin" /> : <Sparkles />} Generate with Flow
        </Button>
        <Button variant="outline" onClick={() => generate("local")} disabled={busy}>
          <Wand2 /> Placeholder
        </Button>
        <Button variant="outline" onClick={() => fileRef.current?.click()} disabled={busy}>
          <ImagePlus /> Upload
        </Button>
        <input
          ref={fileRef}
          type="file"
          accept="image/*"
          hidden
          onChange={async (e) => {
            const f = e.target.files?.[0]
            e.target.value = ""
            if (!f) return
            try {
              const a = await api.upload(projectId, f)
              images.refresh()
              onSelect(a)
              toast.success("Image uploaded")
            } catch (err) {
              toast.error((err as Error).message)
            }
          }}
        />
      </div>

      {job && job.status !== "done" && job.status !== "failed" && (
        <div className="space-y-1">
          <div className="flex justify-between text-xs text-muted-foreground">
            <span>{job.message || "Queued"}</span>
            <span className="tabular-nums">{Math.round(job.progress)}%</span>
          </div>
          <Progress value={job.progress} />
        </div>
      )}

      {/* Project images */}
      <div className="space-y-2">
        <Label>Project images</Label>
        {images.data?.length === 0 && <p className="text-xs text-muted-foreground">No images yet — generate one above.</p>}
        <div className="grid grid-cols-2 gap-2">
          {images.data?.map((a) => (
            <div
              key={a.id}
              className={cn(
                "group relative aspect-video overflow-hidden rounded-xl border bg-muted",
                selectedId === a.id && "ring-2 ring-primary",
              )}
            >
              <button type="button" className="absolute inset-0" onClick={() => onSelect(a)} title={a.prompt ?? undefined}>
                <img src={a.url} alt={a.prompt ?? "Project image"} className="size-full object-cover" loading="lazy" />
              </button>
              <span className="pointer-events-none absolute top-1.5 left-1.5 rounded-full bg-black/55 px-2 py-0.5 text-[10px] text-white">
                {SOURCE_LABEL[a.source]}
              </span>
              {selectedId === a.id && (
                <span className="pointer-events-none absolute top-1.5 right-1.5 flex size-5 items-center justify-center rounded-full bg-primary text-primary-foreground">
                  <Check className="size-3" />
                </span>
              )}
              <button
                type="button"
                aria-label="Delete image"
                className="absolute right-1.5 bottom-1.5 hidden size-7 items-center justify-center rounded-full bg-black/55 text-white group-hover:flex"
                onClick={async () => {
                  await api.deleteAsset(a.id)
                  if (selectedId === a.id) onSelect(null)
                  images.refresh()
                }}
              >
                <Trash2 className="size-3.5" />
              </button>
            </div>
          ))}
        </div>
      </div>
    </fieldset>
  )
}
