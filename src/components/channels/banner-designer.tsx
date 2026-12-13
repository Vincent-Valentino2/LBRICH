import { useEffect, useRef, useState } from "react"
import { Eye, EyeOff, Loader2, Upload } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Slider } from "@/components/ui/slider"
import { Switch } from "@/components/ui/switch"
import { ImagePanel } from "@/components/media/image-panel"
import { api, useApi, type BannerSpec, type Channel } from "@/lib/api"
import { cn } from "@/lib/utils"

/** Live banner designer. Preview shows the TV / desktop / all-devices crop zones. */
export function BannerDesigner({ channel, saved, canApply, onApplied }: { channel: Channel; saved: BannerSpec | null; canApply: boolean; onApplied: () => void }) {
  const opts = useApi(() => api.bannerOptions(), [])
  const fonts = useApi(() => api.thumbnailOptions(), [])
  const [spec, setSpec] = useState<BannerSpec | null>(null)
  const [url, setUrl] = useState<string>()
  const [busy, setBusy] = useState(false)
  const [zones, setZones] = useState(true)
  const abort = useRef<AbortController | null>(null)

  useEffect(() => {
    if (opts.data && !spec) setSpec(saved ?? { ...opts.data.defaults, accent: channel.color })
  }, [opts.data, saved]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!spec) return
    const t = setTimeout(async () => {
      abort.current?.abort()
      const ctrl = new AbortController()
      abort.current = ctrl
      try {
        const blob = await api.bannerPreview(channel.id, spec, ctrl.signal)
        setUrl((old) => (old && URL.revokeObjectURL(old), URL.createObjectURL(blob)))
      } catch (e) {
        if ((e as Error).name !== "AbortError") toast.error((e as Error).message)
      }
    }, 250)
    return () => clearTimeout(t)
  }, [spec, channel.id])

  if (!spec || !opts.data) return <p className="text-sm text-muted-foreground">Loading designer…</p>
  const set = <K extends keyof BannerSpec>(k: K, v: BannerSpec[K]) => setSpec((s) => (s ? { ...s, [k]: v } : s))
  const { size, safe } = opts.data
  const pct = (v: number, of: number) => `${(v / of) * 100}%`

  const range = (label: string, k: keyof BannerSpec, min: number, max: number, step: number) => (
    <div className="space-y-1.5">
      <div className="flex justify-between text-xs"><Label className="text-xs">{label}</Label><span className="tabular-nums text-muted-foreground">{Number(spec[k]).toFixed(step < 1 ? 2 : 0)}</span></div>
      <Slider min={min} max={max} step={step} value={[Number(spec[k])]} onValueChange={([v]) => set(k, v as never)} />
    </div>
  )

  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
      <div className="space-y-3">
        <div className="relative overflow-hidden rounded-xl bg-black">
          {url ? <img src={url} alt="Banner preview" className="aspect-video w-full" /> : <div className="aspect-video" />}
          {zones && (
            <>
              {/* desktop band: full width, 423px tall */}
              <div className="pointer-events-none absolute inset-x-0 border-y-2 border-dashed border-sky-400/80" style={{ top: pct((size.h - safe.h) / 2, size.h), height: pct(safe.h, size.h) }}>
                <span className="absolute top-1 left-2 rounded bg-sky-500/90 px-1.5 text-[10px] text-white">Desktop</span>
              </div>
              {/* all devices safe area */}
              <div
                className="pointer-events-none absolute border-2 border-amber-400"
                style={{ left: pct((size.w - safe.w) / 2, size.w), width: pct(safe.w, size.w), top: pct((size.h - safe.h) / 2, size.h), height: pct(safe.h, size.h) }}
              >
                <span className="absolute -top-5 left-0 rounded bg-amber-500 px-1.5 text-[10px] text-black">Visible on all devices</span>
              </div>
              <span className="pointer-events-none absolute top-2 right-2 rounded bg-black/70 px-1.5 text-[10px] text-white">TV shows everything</span>
            </>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
          <span>2560×1440 · keep text inside the yellow box</span>
          <button type="button" className="flex items-center gap-1 hover:text-foreground" onClick={() => setZones((z) => !z)}>
            {zones ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />} {zones ? "Hide" : "Show"} crop zones
          </button>
        </div>
        <div className="rounded-xl border p-3">
          <div className="mb-2 text-sm font-medium">Background image</div>
          <ImagePanel
            projectId={`channel-${channel.id}`}
            defaultSubject={`wide panoramic scene for a ${channel.niche_id} YouTube channel banner, lots of empty space in the middle`}
            defaultStyleId={channel.image_style_id ?? undefined}
            aspectRatio="16:9"
            selectedId={spec.source?.asset_id ?? undefined}
            onSelect={(a) => set("source", a ? { kind: "asset", asset_id: a.id } : null)}
          />
        </div>
      </div>

      <div className="space-y-4">
        <div className="space-y-1.5">
          <Label className="text-xs">Layout</Label>
          <div className="grid grid-cols-3 gap-2">
            {Object.entries(opts.data.layouts).map(([k, desc]) => (
              <button key={k} type="button" title={desc} onClick={() => set("layout", k as BannerSpec["layout"])}
                className={cn("rounded-lg border px-2 py-1.5 text-xs capitalize hover:bg-accent", spec.layout === k && "border-primary ring-1 ring-primary")}>
                {k}
              </button>
            ))}
          </div>
        </div>
        <div className="space-y-1.5">
          <Label className="text-xs">Name</Label>
          <Input value={spec.headline} onChange={(e) => set("headline", e.target.value)} />
          <p className="text-[11px] text-muted-foreground">{"{channel}"} = “{channel.name}”</p>
        </div>
        <div className="space-y-1.5">
          <Label className="text-xs">Tagline</Label>
          <Input value={spec.subtitle} onChange={(e) => set("subtitle", e.target.value)} placeholder="e.g. New lofi mix every Friday" />
        </div>
        <div className="space-y-1.5">
          <Label className="text-xs">Font</Label>
          <Select value={spec.font} onValueChange={(v) => set("font", v)}>
            <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent>{fonts.data?.fonts.map((f) => <SelectItem key={f.id} value={f.id}>{f.name}</SelectItem>)}</SelectContent>
          </Select>
        </div>
        {range("Name size", "headline_size", 60, 260, 2)}
        {range("Tagline size", "subtitle_size", 28, 140, 2)}
        <div className="grid grid-cols-3 gap-2">
          {(["headline_color", "subtitle_color", "accent"] as const).map((k) => (
            <label key={k} className="space-y-1 text-[11px] text-muted-foreground">
              {k === "headline_color" ? "Name" : k === "subtitle_color" ? "Tagline" : "Accent"}
              <input type="color" value={spec[k]} onChange={(e) => set(k, e.target.value)} className="block h-8 w-full cursor-pointer rounded-md border bg-transparent p-0.5" />
            </label>
          ))}
        </div>
        <label className="flex items-center justify-between rounded-lg border p-2 text-sm">UPPERCASE <Switch checked={spec.uppercase} onCheckedChange={(v) => set("uppercase", v)} /></label>
        {range("Zoom", "zoom", 1, 3, 0.05)}
        {range("Focus left ↔ right", "focus_x", 0, 1, 0.01)}
        {range("Focus top ↕ bottom", "focus_y", 0, 1, 0.01)}
        {range("Brightness", "brightness", 0.3, 1.8, 0.05)}
        {range("Text backdrop", "overlay_strength", 0, 1, 0.05)}
        <Button
          className="w-full"
          disabled={busy || !canApply}
          title={canApply ? undefined : "Reconnect the channel to allow managing it"}
          onClick={async () => {
            setBusy(true)
            try {
              await api.applyBanner(channel.id, spec)
              toast.success("Banner set on YouTube — it can take a few minutes to show")
              onApplied()
            } catch (e) {
              toast.error((e as Error).message, { duration: 10000 })
            } finally {
              setBusy(false)
            }
          }}
        >
          {busy ? <Loader2 className="animate-spin" /> : <Upload />} Set as YouTube banner
        </Button>
      </div>
    </div>
  )
}
