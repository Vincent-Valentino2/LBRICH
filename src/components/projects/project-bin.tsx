import { useEffect, useState } from "react"
import { Loader2, MoreHorizontal, RotateCcw, Trash2 } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { api, useApi, type DeletePreview, type ProjectFormat } from "@/lib/api"
import { nicheById } from "@/lib/presets"
import { cn } from "@/lib/utils"
import { FORMAT_LABEL } from "./project-bits"

const mb = (b: number) =>
  b >= 1e9 ? `${(b / 1e9).toFixed(1)} GB` : b >= 1e6 ? `${Math.round(b / 1e6)} MB` : `${Math.max(1, Math.round(b / 1e3))} KB`

/** Move a project to the Bin, with an Undo in the toast. Nothing is deleted. */
export async function moveToBin(format: ProjectFormat, id: string, title: string, onChanged?: () => void) {
  try {
    await api.binProject(format, id)
    onChanged?.()
    toast.success(`“${title}” moved to the Bin`, {
      description: "Nothing was deleted. Restore it any time from Projects → Bin.",
      duration: 10000,
      action: { label: "Undo", onClick: () => void api.restoreProject(format, id).then(() => onChanged?.()) },
    })
    return true
  } catch (e) {
    toast.error((e as Error).message)
    return false
  }
}

/** ⋯ menu for a project card. */
export function ProjectMenu({ format, id, title, onChanged, className }: {
  format: ProjectFormat; id: string; title: string; onChanged?: () => void; className?: string
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" className={cn("size-7 shrink-0", className)} aria-label={`More for ${title}`}>
          <MoreHorizontal className="size-4" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuItem onSelect={() => void moveToBin(format, id, title, onChanged)}>
          <Trash2 /> Move to Bin
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

/** The Bin: projects moved out of the way. Restore them, or delete them for good after seeing what goes. */
export function ProjectBinDialog({ open, onOpenChange, onChanged }: { open: boolean; onOpenChange: (o: boolean) => void; onChanged?: () => void }) {
  const bin = useApi(() => (open ? api.projectBin() : Promise.resolve([])), [open])
  const [confirm, setConfirm] = useState<{ format: ProjectFormat; id: string; title: string } | null>(null)
  const changed = () => { bin.refresh(); onChanged?.() }

  return (
    <>
      <Dialog open={open} onOpenChange={onOpenChange}>
        <DialogContent className="sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle>Bin</DialogTitle>
            <DialogDescription>
              Projects here are hidden but nothing is deleted yet. Restore one to bring it back, or delete it for good.
            </DialogDescription>
          </DialogHeader>
          {!bin.data && <Loader2 className="animate-spin text-muted-foreground" />}
          {bin.data?.length === 0 && <p className="py-6 text-center text-sm text-muted-foreground">The Bin is empty.</p>}
          <div className="max-h-[60vh] space-y-2 overflow-y-auto">
            {bin.data?.map((b) => {
              const N = nicheById(b.format)
              return (
                <div key={`${b.format}-${b.id}`} className="flex items-center gap-3 rounded-lg border p-2">
                  {b.cover ? <img src={b.cover} alt="" className="aspect-video w-24 rounded object-cover" />
                    : <div className={cn("flex aspect-video w-24 items-center justify-center rounded bg-gradient-to-br text-white/80", N.gradient)}><N.icon className="size-5" /></div>}
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm font-medium">{b.title}</div>
                    <div className="text-xs text-muted-foreground">
                      {FORMAT_LABEL[b.format]} · moved {new Date(b.binned_at).toLocaleDateString()}
                    </div>
                  </div>
                  <Button size="sm" variant="outline" onClick={async () => {
                    try { await api.restoreProject(b.format, b.id); toast.success(`“${b.title}” restored`); changed() }
                    catch (e) { toast.error((e as Error).message) }
                  }}><RotateCcw /> Restore</Button>
                  <Button size="sm" variant="ghost" className="text-destructive hover:text-destructive"
                    onClick={() => setConfirm({ format: b.format, id: b.id, title: b.title })}><Trash2 /> Delete forever</Button>
                </div>
              )
            })}
          </div>
        </DialogContent>
      </Dialog>
      <DeleteForeverDialog target={confirm} onClose={() => setConfirm(null)} onDeleted={changed} />
    </>
  )
}

function DeleteForeverDialog({ target, onClose, onDeleted }: {
  target: { format: ProjectFormat; id: string; title: string } | null; onClose: () => void; onDeleted: () => void
}) {
  const [info, setInfo] = useState<DeletePreview | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    setInfo(null); setErr(null)
    if (target) api.deletePreview(target.format, target.id).then(setInfo).catch((e) => setErr((e as Error).message))
  }, [target])

  const go = async () => {
    if (!target) return
    setBusy(true)
    try {
      const r = await api.deleteProjectForever(target.format, target.id)
      toast.success(`“${target.title}” deleted`, { description: `Freed ${mb(r.freed_bytes)}.` })
      onDeleted(); onClose()
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open={!!target} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Delete “{target?.title}” for good?</DialogTitle>
          <DialogDescription>This can't be undone.</DialogDescription>
        </DialogHeader>
        {err && <p className="text-sm text-destructive">{err}</p>}
        {!info && !err && <Loader2 className="animate-spin text-muted-foreground" />}
        {info && (
          <ul className="list-inside list-disc space-y-1 text-sm">
            <li>Its script, voice, pictures, clips and renders: <b>{mb(info.size_bytes)}</b></li>
            {info.videos > 0 && <li>{info.videos} finished video{info.videos === 1 ? "" : "s"} that never went out</li>}
            {info.published_kept > 0 && (
              <li>{info.published_kept} video{info.published_kept === 1 ? " is" : "s are"} already on YouTube: {info.published_kept === 1 ? "it stays" : "they stay"} there.
                LBRich keeps {info.published_kept === 1 ? "its record" : "their records"} in Finished videos → Bin.</li>
            )}
            {info.running_job && <li className="text-destructive">A job is still running ({info.running_job.message || info.running_job.type}): wait for it first.</li>}
          </ul>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Keep it</Button>
          <Button variant="destructive" disabled={!info || !!info.running_job || busy} onClick={go}>
            {busy ? <Loader2 className="animate-spin" /> : <Trash2 />} Delete forever
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
