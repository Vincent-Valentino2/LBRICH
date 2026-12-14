import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import {
  Check, Eye, EyeOff, ImagePlus, Image as ImageIcon, Layers, Loader2, Palette, Redo2, RotateCcw, Save, SlidersHorizontal, SplitSquareHorizontal, Type, Undo2, X,
} from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Slider } from "@/components/ui/slider"
import { Switch } from "@/components/ui/switch"
import { api, useApi, type Channel, type Content, type ThumbLayout, type ThumbSourceItem, type ThumbSpec } from "@/lib/api"
import { cn } from "@/lib/utils"

const LAYOUT_LABEL: Record<ThumbLayout, string> = {
  classic: "Classic",
  center: "Centred",
  band: "Colour band",
  "big-number": "Big length",
  split: "Split panel",
  minimal: "Minimal",
  item: "Item card",
}
const PLACEHOLDERS = ["{title}", "{item}", "{length}", "{mood}", "{channel}"]

/** Font ids → how the browser draws the same Mac font, so the font list shows each font in itself. */
const FONT_CSS: Record<string, React.CSSProperties> = {
  "avenir-heavy": { fontFamily: "'Avenir Next', Avenir, sans-serif", fontWeight: 800 },
  "futura-bold": { fontFamily: "Futura, sans-serif", fontWeight: 700 },
  "futura-condensed": { fontFamily: "Futura, sans-serif", fontWeight: 800, fontStretch: "condensed" },
  "helvetica-black": { fontFamily: "'Helvetica Neue', Helvetica, sans-serif", fontWeight: 900, fontStretch: "condensed" },
  "arial-rounded": { fontFamily: "'Arial Rounded MT Bold', sans-serif" },
  impact: { fontFamily: "Impact, sans-serif" },
  "arial-black": { fontFamily: "'Arial Black', sans-serif" },
  "georgia-bold": { fontFamily: "Georgia, serif", fontWeight: 700 },
  didot: { fontFamily: "Didot, serif" },
  "helvetica-thin": { fontFamily: "'Helvetica Neue', Helvetica, sans-serif", fontWeight: 100 },
  "bradley-hand": { fontFamily: "'Bradley Hand', cursive", fontWeight: 700 },
  "courier-bold": { fontFamily: "'Courier New', monospace", fontWeight: 700 },
}

/** Quick starting points — each only changes the look, not the image. */
const PRESETS: { name: string; patch: Partial<ThumbSpec> }[] = [
  { name: "Item card", patch: { layout: "item", font: "avenir-heavy", uppercase: false, headline: "{item}", headline_size: 84, headline_color: "#111111", subtitle: "", badge: "", stroke: 0, shadow: false, overlay_strength: 1, vignette: 0 } },
  { name: "Cozy classic", patch: { layout: "classic", font: "avenir-heavy", uppercase: false, headline: "{title}", subtitle: "{length}", badge: "{mood}", headline_color: "#ffffff", subtitle_color: "#ffd36b", stroke: 0, shadow: true } },
  { name: "Bold hours", patch: { layout: "big-number", font: "futura-condensed", uppercase: true, subtitle: "{length}", headline: "{mood}", badge: "", subtitle_color: "#ffd36b", headline_color: "#ffffff" } },
  { name: "Clean minimal", patch: { layout: "minimal", badge: "{mood} · {length}", font: "arial-rounded", uppercase: false } },
  { name: "Poster", patch: { layout: "center", font: "didot", uppercase: true, headline: "{mood}", subtitle: "{length} of calm", badge: "", headline_size: 120, subtitle_color: "#ffffff", overlay_strength: 0.5 } },
  { name: "Magazine", patch: { layout: "split", font: "georgia-bold", uppercase: false, headline: "{title}", subtitle: "{length}", badge: "{channel}" } },
  { name: "Banner", patch: { layout: "band", font: "helvetica-black", uppercase: true, headline: "{mood} — {length}", subtitle: "", badge: "" } },
  { name: "Loud", patch: { layout: "center", font: "impact", uppercase: true, headline: "{title}", subtitle: "", badge: "{length}", headline_color: "#ffe14d", stroke: 6, shadow: true, overlay_strength: 0.35 } },
  { name: "Handwritten", patch: { layout: "classic", font: "bradley-hand", uppercase: false, headline: "{title}", subtitle: "{length}", badge: "", headline_color: "#ffffff", subtitle_color: "#ffd36b", stroke: 0 } },
]

/** A tiny picture of where each layout puts things. */
function LayoutSketch({ layout, accent }: { layout: ThumbLayout; accent: string }) {
  const bar = (w: string, extra = "") => <span className={cn("block h-1.5 rounded-full bg-white", extra)} style={{ width: w }} />
  return (
    <div className="relative aspect-video w-full overflow-hidden rounded-md bg-gradient-to-br from-slate-500 to-slate-700">
      {layout === "classic" && (
        <>
          <span className="absolute inset-x-0 bottom-0 h-2/3 bg-gradient-to-t from-black/70 to-transparent" />
          <span className="absolute top-1.5 left-1.5 h-1.5 w-5 rounded-full" style={{ background: accent }} />
          <span className="absolute bottom-2 left-1.5 space-y-0.5">{bar("2.4rem")}{bar("1.6rem")}{bar("1rem", "bg-amber-300")}</span>
        </>
      )}
      {layout === "center" && (
        <>
          <span className="absolute inset-0 bg-black/40" />
          <span className="absolute inset-0 flex flex-col items-center justify-center gap-0.5">{bar("2.6rem", "h-2")}{bar("1.4rem", "bg-amber-300")}</span>
        </>
      )}
      {layout === "band" && (
        <span className="absolute inset-x-0 bottom-0 flex h-1/3 items-center px-1.5" style={{ background: accent }}>{bar("2.6rem")}</span>
      )}
      {layout === "big-number" && (
        <span className="absolute bottom-1.5 left-1.5 space-y-0.5"><span className="block h-4 w-9 rounded bg-amber-300" />{bar("1.6rem")}</span>
      )}
      {layout === "split" && (
        <span className="absolute inset-y-0 left-0 flex w-1/2 flex-col justify-center gap-0.5 px-1.5" style={{ background: accent }}>{bar("1.8rem")}{bar("1.2rem")}</span>
      )}
      {layout === "minimal" && <span className="absolute right-1.5 bottom-1.5 h-1.5 w-6 rounded-full bg-white/90" />}
      {layout === "item" && (
        <span className="absolute inset-0 flex flex-col items-center justify-center gap-1 bg-neutral-50">
          <span className="size-5 rounded-full border-2 border-neutral-900" style={{ background: accent }} />
          <span className="block h-1.5 w-8 rounded-full bg-neutral-900" />
        </span>
      )}
    </div>
  )
}

function Field({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between">
        <Label className="text-xs">{label}</Label>
        {hint && <span className="text-[11px] text-muted-foreground tabular-nums">{hint}</span>}
      </div>
      {children}
    </div>
  )
}

function Range({ label, value, min, max, step, onChange, fmt, reset }: {
  label: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void; fmt?: (v: number) => string; reset?: number
}) {
  return (
    <Field label={label} hint={fmt ? fmt(value) : String(value)}>
      <div className="flex items-center gap-2">
        <Slider min={min} max={max} step={step} value={[value]} onValueChange={([v]) => onChange(v)} className="flex-1" />
        {reset !== undefined && (
          <button type="button" aria-label={`Reset ${label}`} title="Reset" disabled={value === reset} onClick={() => onChange(reset)}
            className="rounded p-0.5 text-muted-foreground hover:text-foreground disabled:opacity-30">
            <RotateCcw className="size-3" />
          </button>
        )}
      </div>
    </Field>
  )
}

function Color({ label, value, onChange, swatches, fromImage }: { label: string; value: string; onChange: (v: string) => void; swatches: string[]; fromImage: string[] }) {
  return (
    <Field label={label} hint={value.toUpperCase()}>
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center gap-1.5">
          <input type="color" value={value} onChange={(e) => onChange(e.target.value)} className="size-8 shrink-0 cursor-pointer rounded-md border bg-transparent p-0.5" aria-label={label} />
          {swatches.map((c) => (
            <button key={c} type="button" aria-label={c} title={c} onClick={() => onChange(c)}
              className={cn("size-6 rounded-full border", value.toLowerCase() === c.toLowerCase() && "ring-2 ring-primary ring-offset-1 ring-offset-background")} style={{ background: c }} />
          ))}
        </div>
        {fromImage.length > 0 && (
          <div className="flex items-center gap-1.5">
            <span className="w-8 text-[10px] leading-tight text-muted-foreground">from image</span>
            {fromImage.map((c) => (
              <button key={c} type="button" aria-label={c} title={c} onClick={() => onChange(c)}
                className={cn("size-6 rounded-md border", value.toLowerCase() === c.toLowerCase() && "ring-2 ring-primary ring-offset-1 ring-offset-background")} style={{ background: c }} />
            ))}
          </div>
        )}
      </div>
    </Field>
  )
}

function TextField({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  const ref = useRef<HTMLInputElement>(null)
  return (
    <Field label={label}>
      <Input ref={ref} value={value} onChange={(e) => onChange(e.target.value)} placeholder="Leave empty to hide" />
      <div className="flex flex-wrap gap-1">
        {PLACEHOLDERS.map((p) => (
          <button
            key={p}
            type="button"
            className="rounded-full border px-2 py-0.5 font-mono text-[10px] text-muted-foreground hover:bg-accent"
            onClick={() => {
              const el = ref.current
              const at = el?.selectionStart ?? value.length
              onChange(value.slice(0, at) + p + value.slice(at))
            }}
          >
            {p}
          </button>
        ))}
      </div>
    </Field>
  )
}

/** A few strong colours from a picture (for text and accent that match the image). */
async function paletteOf(url: string): Promise<string[]> {
  const img = new Image()
  img.src = url
  await img.decode()
  const c = document.createElement("canvas")
  c.width = 48
  c.height = 27
  const g = c.getContext("2d")
  if (!g) return []
  g.drawImage(img, 0, 0, c.width, c.height)
  const px = g.getImageData(0, 0, c.width, c.height).data
  const buckets = new Map<string, { n: number; r: number; g: number; b: number }>()
  for (let i = 0; i < px.length; i += 4) {
    const [r, gr, b] = [px[i], px[i + 1], px[i + 2]]
    const key = `${r >> 5}-${gr >> 5}-${b >> 5}`
    const e = buckets.get(key) ?? { n: 0, r: 0, g: 0, b: 0 }
    e.n++; e.r += r; e.g += gr; e.b += b
    buckets.set(key, e)
  }
  const toHex = (n: number) => Math.round(Math.max(0, Math.min(255, n))).toString(16).padStart(2, "0")
  const colors = [...buckets.values()]
    .map((e) => {
      const [r, gr, b] = [e.r / e.n, e.g / e.n, e.b / e.n]
      const max = Math.max(r, gr, b), min = Math.min(r, gr, b)
      const sat = max ? (max - min) / max : 0
      // Vivid, not-too-dark colours win; brighten them a little so text stays readable.
      const lift = max < 160 ? 160 / Math.max(1, max) : 1
      return { hex: `#${toHex(r * lift)}${toHex(gr * lift)}${toHex(b * lift)}`, score: e.n * (0.3 + sat) * (max > 40 ? 1 : 0.1) }
    })
    .sort((a, b) => b.score - a.score)
    .map((x) => x.hex)
  return [...new Set(colors)].slice(0, 6)
}

type Panel = "style" | "text" | "colors" | "image"

/** Full-screen thumbnail designer: live preview on the left, controls on the right. */
export function ThumbnailEditor({
  open,
  item,
  channel,
  onClose,
  onSaved,
}: {
  open: boolean
  item: Content
  channel: Channel | null
  onClose: () => void
  onSaved: (c: Content) => void
}) {
  const options = useApi(() => api.thumbnailOptions(), [])
  const [spec, setSpecRaw] = useState<ThumbSpec | null>(null)
  const [initial, setInitial] = useState<ThumbSpec | null>(null)
  const [past, setPast] = useState<ThumbSpec[]>([])
  const [future, setFuture] = useState<ThumbSpec[]>([])
  const lastPush = useRef(0)
  const [sources, setSources] = useState<ThumbSourceItem[]>([])
  const [ctx, setCtx] = useState<Record<string, string>>({})
  const [previewUrl, setPreviewUrl] = useState<string>()
  const vertical = item.kind.endsWith("_short") // Shorts get a 9:16 thumbnail
  const ar = vertical ? "aspect-[9/16]" : "aspect-video"
  const [presetUrls, setPresetUrls] = useState<Record<string, string>>({})
  const [imageColors, setImageColors] = useState<string[]>([])
  const [bytes, setBytes] = useState(0)
  const [rendering, setRendering] = useState(false)
  const [saving, setSaving] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [overlay, setOverlay] = useState(true)
  const [compare, setCompare] = useState(false)
  const [panel, setPanel] = useState<Panel>("style")
  const abort = useRef<AbortController | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)

  /** Every change goes through here so it can be undone; quick slider drags count as one step. */
  const setSpec = (next: ThumbSpec | ((s: ThumbSpec) => ThumbSpec)) => {
    if (!spec) return
    const value = typeof next === "function" ? next(spec) : next
    const now = Date.now()
    if (now - lastPush.current > 500) setPast([...past.slice(-60), spec])
    lastPush.current = now
    setFuture([])
    setSpecRaw(value)
  }
  const undo = () => {
    if (!past.length || !spec) return
    setFuture([spec, ...future])
    setSpecRaw(past[past.length - 1])
    setPast(past.slice(0, -1))
    lastPush.current = 0
  }
  const redo = () => {
    if (!future.length || !spec) return
    setPast([...past, spec])
    setSpecRaw(future[0])
    setFuture(future.slice(1))
    lastPush.current = 0
  }

  const loadState = useCallback(async () => {
    const s = await api.thumbnailEditor(item.id)
    setSources(s.sources)
    setCtx(s.context)
    return s
  }, [item.id])

  useEffect(() => {
    if (!open) return
    setSpecRaw(null)
    setPast([])
    setFuture([])
    loadState()
      .then((s) => {
        setSpecRaw(s.spec)
        setInitial(s.spec)
      })
      .catch((e) => toast.error((e as Error).message))
  }, [open, loadState])

  // Live preview — debounced, cancels stale renders
  useEffect(() => {
    if (!open || !spec) return
    const t = setTimeout(async () => {
      abort.current?.abort()
      const ctrl = new AbortController()
      abort.current = ctrl
      setRendering(true)
      try {
        const { blob, bytes } = await api.thumbnailPreview(item.id, spec, ctrl.signal)
        setPreviewUrl((old) => {
          if (old) URL.revokeObjectURL(old)
          return URL.createObjectURL(blob)
        })
        setBytes(bytes)
      } catch (e) {
        if ((e as Error).name !== "AbortError") toast.error((e as Error).message)
      } finally {
        if (!ctrl.signal.aborted) setRendering(false)
      }
    }, 200)
    return () => clearTimeout(t)
  }, [spec, open, item.id])

  // Real previews of each quick style on the current picture (re-made when the picture changes)
  const sourceKey = JSON.stringify(spec?.source ?? null)
  useEffect(() => {
    if (!open || !spec) return
    let stop = false
    const made: string[] = []
    ;(async () => {
      for (const p of PRESETS) {
        if (stop) break
        try {
          const { blob } = await api.thumbnailPreview(item.id, { ...spec, ...p.patch, accent: spec.accent })
          const u = URL.createObjectURL(blob)
          made.push(u)
          if (!stop) setPresetUrls((m) => ({ ...m, [p.name]: u }))
        } catch { /* a missing preview just shows the name */ }
      }
    })()
    return () => { stop = true; made.forEach((u) => URL.revokeObjectURL(u)) }
  }, [open, item.id, sourceKey]) // eslint-disable-line react-hooks/exhaustive-deps

  // Colours from the chosen picture
  const sourceUrl = useMemo(() => sources.find((s) => spec?.source?.kind === s.kind && (s.kind === "asset" ? spec.source.asset_id === s.asset_id : spec.source?.t === s.t))?.url, [sources, spec?.source])
  useEffect(() => {
    if (!sourceUrl) return setImageColors([])
    paletteOf(sourceUrl).then(setImageColors).catch(() => setImageColors([]))
  }, [sourceUrl])

  const set = <K extends keyof ThumbSpec>(k: K, v: ThumbSpec[K]) => setSpec((s) => ({ ...s, [k]: v }))
  const patch = (p: Partial<ThumbSpec>) => setSpec((s) => ({ ...s, ...p }))
  const swatches = useMemo(() => [...new Set(["#ffffff", "#111111", "#ffd36b", "#ff6b9a", "#7fe3c4", channel?.color ?? "#6c4df7"])], [channel?.color])
  const isSource = (s: ThumbSourceItem) =>
    spec?.source?.kind === s.kind && (s.kind === "asset" ? spec.source.asset_id === s.asset_id : spec.source?.t === s.t)
  const changed = !!spec && !!initial && JSON.stringify(spec) !== JSON.stringify(initial)

  const save = async () => {
    if (!spec || saving) return
    setSaving(true)
    try {
      const c = await api.saveThumbnail(item.id, spec)
      onSaved(c)
      toast.success("Thumbnail saved — it'll be used for the upload")
      onClose()
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  const uploadImage = async (file: File) => {
    setUploading(true)
    try {
      const a = await api.upload(item.project_id, file)
      await loadState()
      set("source", { kind: "asset", asset_id: a.id, t: null })
      toast.success("Image added")
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setUploading(false)
    }
  }

  const close = () => {
    if (changed && !window.confirm("Close the designer without saving this thumbnail?")) return
    onClose()
  }

  // Shortcuts: ⌘Z undo, ⇧⌘Z redo, ⌘S save
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey)) return
      const k = e.key.toLowerCase()
      const typing = (e.target as HTMLElement)?.tagName === "INPUT" && (e.target as HTMLInputElement).type === "text"
      if (k === "z" && !typing) { e.preventDefault(); if (e.shiftKey) redo(); else undo() }
      if (k === "s") { e.preventDefault(); save() }
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  })

  const lengthBadge =
    `${Math.floor(item.duration_sec / 3600) ? `${Math.floor(item.duration_sec / 3600)}:` : ""}` +
    `${String(Math.floor((item.duration_sec % 3600) / 60)).padStart(2, "0")}:${String(Math.round(item.duration_sec % 60)).padStart(2, "0")}`
  const shown = compare && item.thumbnail_url ? item.thumbnail_url : previewUrl

  return (
    <Dialog open={open} onOpenChange={(o) => !o && close()}>
      <DialogContent showCloseButton={false} className="flex h-svh max-h-svh w-screen max-w-none flex-col gap-0 overflow-hidden rounded-none border-0 p-0 sm:max-w-none">
        {/* Top bar */}
        <header className="flex items-center gap-2 border-b px-4 py-2.5">
          <span className="flex size-8 items-center justify-center rounded-lg bg-violet-500/15 text-violet-600 dark:text-violet-300"><Palette className="size-4" /></span>
          <div className="min-w-0 flex-1">
            <DialogTitle className="text-base">Thumbnail designer</DialogTitle>
            <DialogDescription className="truncate text-xs">{item.title}</DialogDescription>
          </div>
          <Button variant="ghost" size="icon" onClick={undo} disabled={!past.length} title="Undo (⌘Z)" aria-label="Undo"><Undo2 /></Button>
          <Button variant="ghost" size="icon" onClick={redo} disabled={!future.length} title="Redo (⇧⌘Z)" aria-label="Redo"><Redo2 /></Button>
          <Button variant="ghost" size="sm" onClick={() => initial && setSpec(initial)} disabled={!changed} title="Back to how it was when you opened it"><RotateCcw /> Reset</Button>
          <div className="mx-1 h-6 w-px bg-border" />
          {channel && spec && (
            <Button variant="outline" size="sm" title="New videos on this channel start from this look"
              onClick={async () => {
                try {
                  await api.saveChannelThumbnailStyle(channel.id, spec)
                  toast.success(`Saved as ${channel.name}'s thumbnail style — new videos start from it`)
                } catch (e) {
                  toast.error((e as Error).message)
                }
              }}>
              <Check /> Use for {channel.name}
            </Button>
          )}
          <Button onClick={save} disabled={saving || !spec} title="Save (⌘S)">
            {saving ? <Loader2 className="animate-spin" /> : <Save />} Save thumbnail
          </Button>
          <Button variant="ghost" size="icon" onClick={close} aria-label="Close"><X /></Button>
        </header>

        {!spec || !options.data ? (
          <div className="flex flex-1 items-center justify-center text-sm text-muted-foreground"><Loader2 className="mr-2 size-4 animate-spin" /> Loading designer…</div>
        ) : (
          <div className="grid min-h-0 flex-1 lg:grid-cols-[minmax(0,1fr)_400px]">
            {/* Canvas */}
            <div className="flex min-h-0 flex-col gap-4 overflow-y-auto bg-[repeating-conic-gradient(var(--color-muted)_0%_25%,transparent_0%_50%)] bg-[length:20px_20px] p-4 lg:p-8">
              <div className={cn("mx-auto w-full space-y-3", vertical ? "max-w-sm" : "max-w-5xl")}>
                <div className="relative overflow-hidden rounded-2xl bg-black shadow-xl ring-1 ring-black/10">
                  {shown ? <img src={shown} alt="Thumbnail preview" className={cn(ar, "w-full")} /> : <div className={ar} />}
                  {overlay && (
                    <span className="pointer-events-none absolute right-[1.5%] bottom-[2.5%] rounded bg-black/80 px-1.5 py-0.5 text-[11px] font-semibold text-white">{lengthBadge}</span>
                  )}
                  {compare && <span className="absolute top-3 left-3 rounded-full bg-black/70 px-2.5 py-1 text-xs text-white">Current thumbnail</span>}
                  {rendering && !compare && <span className="absolute top-3 right-3 flex items-center gap-1.5 rounded-full bg-black/60 px-2.5 py-1 text-xs text-white"><Loader2 className="size-3 animate-spin" /> Updating</span>}
                </div>
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className={cn("rounded-full px-2 py-0.5", bytes > 2e6 ? "bg-destructive/15 text-destructive" : "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300")}>
                    {vertical ? "1080×1920" : "1280×720"} · {bytes ? `${(bytes / 1e6).toFixed(2)} MB` : "…"} {bytes > 2e6 ? "— over YouTube's 2 MB" : "· fits YouTube"}
                  </span>
                  <button type="button" className="flex items-center gap-1 rounded-full border bg-background px-2.5 py-0.5 hover:bg-accent" onClick={() => setOverlay((o) => !o)}>
                    {overlay ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />} Length badge
                  </button>
                  {item.thumbnail_url && (
                    <button type="button" className="flex items-center gap-1 rounded-full border bg-background px-2.5 py-0.5 select-none hover:bg-accent"
                      onPointerDown={() => setCompare(true)} onPointerUp={() => setCompare(false)} onPointerLeave={() => setCompare(false)}>
                      <SplitSquareHorizontal className="size-3.5" /> Hold to compare
                    </button>
                  )}
                </div>

                {/* How it looks in the feed */}
                <div className="rounded-2xl border bg-background/90 p-4 backdrop-blur">
                  <div className="mb-3 text-xs font-medium">How viewers see it</div>
                  <div className="flex flex-wrap items-start gap-6">
                    <div className={vertical ? "w-[180px]" : "w-[300px]"}>
                      {previewUrl && <img src={previewUrl} alt="" className={cn(ar, "w-full rounded-xl")} />}
                      <div className="mt-2 flex gap-2">
                        <span className="size-8 shrink-0 rounded-full" style={{ background: channel?.color ?? "#888" }} />
                        <div className="min-w-0">
                          <div className="line-clamp-2 text-sm font-medium leading-snug">{item.title}</div>
                          <div className="text-xs text-muted-foreground">{channel?.name ?? "Your channel"} · 1.2K views · 2 days ago</div>
                        </div>
                      </div>
                    </div>
                    <div className={cn("flex gap-2", vertical ? "w-[260px]" : "w-[340px]")}>
                      {previewUrl && <img src={previewUrl} alt="" className={cn(ar, "shrink-0 rounded-lg", vertical ? "w-[96px]" : "w-[168px]")} />}
                      <div className="min-w-0">
                        <div className="line-clamp-2 text-xs font-medium leading-snug">{item.title}</div>
                        <div className="text-[11px] text-muted-foreground">{channel?.name ?? "Your channel"}</div>
                      </div>
                    </div>
                  </div>
                  <p className="mt-3 text-[11px] text-muted-foreground">Most people see it this small — keep the text big and short.</p>
                </div>
              </div>
            </div>

            {/* Controls */}
            <div className="flex min-h-0 flex-col border-l bg-background">
              <nav className="grid grid-cols-4 border-b">
                {([["style", "Style", Layers], ["text", "Text", Type], ["colors", "Colours", Palette], ["image", "Image", SlidersHorizontal]] as const).map(([k, label, Icon]) => (
                  <button key={k} type="button" onClick={() => setPanel(k)}
                    className={cn("flex flex-col items-center gap-0.5 border-b-2 py-2 text-xs transition-colors",
                      panel === k ? "border-primary font-medium text-foreground" : "border-transparent text-muted-foreground hover:text-foreground")}>
                    <Icon className="size-4" /> {label}
                  </button>
                ))}
              </nav>
              <div className="min-h-0 flex-1 space-y-5 overflow-y-auto p-4">
                {panel === "style" && (
                  <>
                    <Field label="Quick styles">
                      <div className="grid grid-cols-2 gap-2">
                        {PRESETS.map((p) => (
                          <button key={p.name} type="button" onClick={() => patch(p.patch)}
                            className="group overflow-hidden rounded-xl border text-left transition-colors hover:border-primary">
                            {presetUrls[p.name] ? (
                              <img src={presetUrls[p.name]} alt="" className={cn(ar, "w-full object-cover")} />
                            ) : (
                              <div className={cn(ar, "flex items-center justify-center bg-muted")}><Loader2 className="size-4 animate-spin text-muted-foreground" /></div>
                            )}
                            <div className="px-2 py-1.5 text-xs font-medium group-hover:text-primary">{p.name}</div>
                          </button>
                        ))}
                      </div>
                    </Field>
                    <Field label="Layout">
                      <div className="grid grid-cols-3 gap-2">
                        {(Object.keys(options.data.layouts) as ThumbLayout[]).map((l) => (
                          <button key={l} type="button" onClick={() => set("layout", l)} title={options.data!.layouts[l]}
                            className={cn("space-y-1 rounded-xl border p-1.5 text-left transition-colors hover:bg-accent", spec.layout === l && "border-primary bg-primary/5 ring-1 ring-primary")}>
                            <LayoutSketch layout={l} accent={spec.accent} />
                            <div className="px-0.5 text-[11px] font-medium">{LAYOUT_LABEL[l]}</div>
                          </button>
                        ))}
                      </div>
                    </Field>
                    <Field label="Font">
                      <div className="grid grid-cols-2 gap-1.5">
                        {options.data.fonts.map((f) => (
                          <button key={f.id} type="button" onClick={() => set("font", f.id)}
                            className={cn("truncate rounded-lg border px-2.5 py-2 text-left text-base transition-colors hover:bg-accent", spec.font === f.id && "border-primary bg-primary/5 ring-1 ring-primary")}
                            style={FONT_CSS[f.id]}>
                            {f.name.replace(/ \(.*\)$/, "")}
                          </button>
                        ))}
                      </div>
                    </Field>
                  </>
                )}

                {panel === "text" && (
                  <>
                    <TextField label="Headline" value={spec.headline} onChange={(v) => set("headline", v)} />
                    <Range label="Headline size" value={spec.headline_size} min={40} max={180} step={2} onChange={(v) => set("headline_size", v)} reset={92} />
                    <TextField label="Subtitle" value={spec.subtitle} onChange={(v) => set("subtitle", v)} />
                    <Range label="Subtitle size" value={spec.subtitle_size} min={20} max={120} step={2} onChange={(v) => set("subtitle_size", v)} reset={46} />
                    <TextField label="Badge" value={spec.badge} onChange={(v) => set("badge", v)} />
                    <div className="grid grid-cols-2 gap-2">
                      <label className="flex items-center justify-between rounded-lg border p-2.5 text-sm">UPPERCASE <Switch checked={spec.uppercase} onCheckedChange={(v) => set("uppercase", v)} /></label>
                      <label className="flex items-center justify-between rounded-lg border p-2.5 text-sm">Shadow <Switch checked={spec.shadow} onCheckedChange={(v) => set("shadow", v)} /></label>
                    </div>
                    <Range label="Outline" value={spec.stroke} min={0} max={10} step={1} onChange={(v) => set("stroke", v)} fmt={(v) => (v ? `${v}px` : "off")} reset={0} />
                    <div className="rounded-lg bg-muted/60 p-2.5 text-[11px] text-muted-foreground">
                      <div className="mb-1 font-medium text-foreground">Placeholders fill in by themselves</div>
                      {Object.entries(ctx).filter(([, v]) => v).map(([k, v]) => <div key={k}><span className="font-mono">{`{${k}}`}</span> → “{v}”</div>)}
                      <div className="mt-1">Emoji are left out (the fonts can't draw them).</div>
                    </div>
                  </>
                )}

                {panel === "colors" && (
                  <>
                    <Color label="Headline" value={spec.headline_color} onChange={(v) => set("headline_color", v)} swatches={swatches} fromImage={imageColors} />
                    <Color label="Subtitle" value={spec.subtitle_color} onChange={(v) => set("subtitle_color", v)} swatches={swatches} fromImage={imageColors} />
                    <Color label="Accent (badge, band, panel)" value={spec.accent} onChange={(v) => set("accent", v)} swatches={swatches} fromImage={imageColors} />
                    <Color label="Badge text" value={spec.badge_color} onChange={(v) => set("badge_color", v)} swatches={swatches} fromImage={imageColors} />
                    {imageColors.length > 0 && (
                      <Button variant="outline" size="sm" className="w-full" onClick={() => patch({ accent: imageColors[0], subtitle_color: imageColors[1] ?? imageColors[0] })}>
                        <Palette /> Match colours to the image
                      </Button>
                    )}
                  </>
                )}

                {panel === "image" && (
                  <>
                    <Field label="Picture">
                      <div className="grid grid-cols-2 gap-2">
                        {sources.map((s) => (
                          <button key={`${s.kind}-${s.asset_id ?? s.t}`} type="button"
                            onClick={() => set("source", { kind: s.kind, asset_id: s.asset_id ?? null, t: s.t ?? null })}
                            className={cn("overflow-hidden rounded-xl border text-left transition-colors", isSource(s) ? "border-primary ring-1 ring-primary" : "hover:border-foreground/30")}>
                            <img src={s.url} alt="" className="aspect-video w-full object-cover" loading="lazy" />
                            <div className="truncate px-2 py-1 text-[11px]">{s.label}</div>
                          </button>
                        ))}
                        <button type="button" onClick={() => fileRef.current?.click()} disabled={uploading}
                          className="flex aspect-video flex-col items-center justify-center gap-1 rounded-xl border border-dashed text-xs text-muted-foreground transition-colors hover:bg-accent">
                          {uploading ? <Loader2 className="size-5 animate-spin" /> : <ImagePlus className="size-5" />} Upload your own
                        </button>
                        <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp" className="hidden"
                          onChange={(e) => { const f = e.target.files?.[0]; if (f) uploadImage(f); e.target.value = "" }} />
                      </div>
                    </Field>
                    <div className="space-y-4 rounded-xl border p-3">
                      <div className="flex items-center gap-1.5 text-xs font-medium"><ImageIcon className="size-3.5" /> Crop</div>
                      <Range label="Zoom" value={spec.zoom} min={1} max={3} step={0.05} onChange={(v) => set("zoom", v)} fmt={(v) => `${v.toFixed(2)}×`} reset={1} />
                      <Range label="Left ↔ right" value={spec.focus_x} min={0} max={1} step={0.01} onChange={(v) => set("focus_x", v)} fmt={(v) => `${Math.round(v * 100)}%`} reset={0.5} />
                      <Range label="Top ↕ bottom" value={spec.focus_y} min={0} max={1} step={0.01} onChange={(v) => set("focus_y", v)} fmt={(v) => `${Math.round(v * 100)}%`} reset={0.5} />
                    </div>
                    <div className="space-y-4 rounded-xl border p-3">
                      <div className="flex items-center gap-1.5 text-xs font-medium"><SlidersHorizontal className="size-3.5" /> Adjust</div>
                      <Range label="Brightness" value={spec.brightness} min={0.3} max={1.8} step={0.05} onChange={(v) => set("brightness", v)} fmt={(v) => v.toFixed(2)} reset={1} />
                      <Range label="Contrast" value={spec.contrast} min={0.5} max={1.8} step={0.05} onChange={(v) => set("contrast", v)} fmt={(v) => v.toFixed(2)} reset={1.05} />
                      <Range label="Saturation" value={spec.saturation} min={0} max={2} step={0.05} onChange={(v) => set("saturation", v)} fmt={(v) => v.toFixed(2)} reset={1.1} />
                      <Range label="Background blur" value={spec.blur} min={0} max={20} step={1} onChange={(v) => set("blur", v)} reset={0} />
                      <Range label="Vignette" value={spec.vignette} min={0} max={1} step={0.05} onChange={(v) => set("vignette", v)} fmt={(v) => `${Math.round(v * 100)}%`} reset={0.35} />
                      <Range label="Text backdrop" value={spec.overlay_strength} min={0} max={1} step={0.05} onChange={(v) => set("overlay_strength", v)} fmt={(v) => `${Math.round(v * 100)}%`} reset={0.65} />
                    </div>
                  </>
                )}
              </div>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
