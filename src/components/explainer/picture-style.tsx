import { useState } from "react"
import { Link } from "react-router-dom"
import { Check, FlaskConical, ImageOff, Loader2, Paintbrush } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { api, useApi, type PictureStyle } from "@/lib/api"
import { cn } from "@/lib/utils"

/** The channel's picture style with the Style Lab's sample pictures, and a gallery to change it. */
export function PictureStyleField({ channelId, current, onChanged }: { channelId: string | null; current: string; onChanged: () => void }) {
  const styles = useApi(() => api.explainerPictureStyles(), [])
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState<string>()
  const list = styles.data ?? []
  const cur = list.find((s) => s.prompt.trim() === current.trim())
  const noSamples = list.filter((s) => !s.samples.length)

  const pick = async (s: PictureStyle) => {
    if (!channelId) return
    setBusy(s.id)
    try {
      await api.setPictureStyle(channelId, s.name, s.prompt)
      toast.success(`“${s.name}” is now this channel's picture style. New pictures use it; redraw pictures to restyle old ones`)
      setOpen(false)
      onChanged()
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setBusy(undefined)
    }
  }

  const drawSamples = async () => {
    try {
      const d = await api.labDefaults()
      await api.labStart(noSamples.map(({ id, name, prompt }) => ({ id, name, prompt })), d.samples, null)
      toast.success(`Drawing samples for ${noSamples.length} styles in Flow. Watch them in the Style lab`, { duration: 8000 })
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  return (
    <div className="space-y-1.5 pt-1">
      <span className="text-xs font-medium">Picture style</span>
      <div className="rounded-lg border p-2">
        <Samples urls={cur?.samples ?? []} />
        <div className="mt-2 flex items-center gap-2">
          <div className="min-w-0 flex-1 truncate text-sm">{cur?.name ?? (current ? "Custom style" : "The look's default")}</div>
          <Button size="sm" variant="outline" disabled={!channelId} onClick={() => setOpen(true)}><Paintbrush /> Change style</Button>
        </div>
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-4xl">
          <DialogHeader>
            <DialogTitle>Picture style</DialogTitle>
            <DialogDescription>How Flow draws every picture for this channel. The samples are the same 4 scenes drawn in each style in the Style lab.</DialogDescription>
          </DialogHeader>
          {noSamples.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-muted/40 p-2.5 text-sm">
              <span className="flex-1">{noSamples.length} style{noSamples.length === 1 ? " has" : "s have"} no samples yet.</span>
              <Button size="sm" variant="outline" onClick={drawSamples}><Paintbrush /> Draw samples in Flow ({noSamples.length * 4} pictures)</Button>
              <Button size="sm" variant="ghost" asChild><Link to="/explainers/style-lab"><FlaskConical /> Style lab</Link></Button>
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {list.map((s) => {
              const on = s.prompt.trim() === current.trim()
              return (
                <button key={s.id} type="button" disabled={!!busy} onClick={() => pick(s)} title={s.prompt}
                  className={cn("rounded-xl border p-2 text-left transition-colors hover:bg-accent", on && "border-primary ring-1 ring-primary")}>
                  <Samples urls={s.samples} />
                  <div className="mt-2 flex items-center gap-1.5 text-sm font-medium">
                    {busy === s.id ? <Loader2 className="size-4 animate-spin" /> : on && <Check className="size-4 text-primary" />}
                    <span className="truncate">{s.name}</span>
                    {s.saved && <span className="ml-auto rounded-full bg-muted px-1.5 text-[10px] font-normal text-muted-foreground">saved</span>}
                  </div>
                </button>
              )
            })}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  )
}

function Samples({ urls }: { urls: string[] }) {
  if (!urls.length) {
    return (
      <div className="flex aspect-[2/1] items-center justify-center gap-1.5 rounded-md bg-muted text-xs text-muted-foreground">
        <ImageOff className="size-4" /> No samples yet
      </div>
    )
  }
  return (
    <div className="grid grid-cols-4 gap-1">
      {urls.slice(0, 4).map((u) => <img key={u} src={u} alt="" loading="lazy" className="aspect-square w-full rounded-md border bg-white object-contain" />)}
    </div>
  )
}
