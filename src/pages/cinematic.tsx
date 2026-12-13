import { useRef, useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { Clapperboard, FileJson, Loader2, Plus, Upload } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Progress } from "@/components/ui/progress"
import { Textarea } from "@/components/ui/textarea"
import { PageHeader } from "@/components/layout/app-layout"
import { api, useApi, type CinematicSummary } from "@/lib/api"
import { cn } from "@/lib/utils"

/** What to do next with a story, from its summary. */
function nextStep(s: CinematicSummary): { label: string; done?: boolean } {
  if (s.has_final) return { label: "Finished: in Finished videos", done: true }
  if (!s.shot_total) return { label: "Next: write the scenes" }
  if (s.problems) return { label: `Next: fill in ${s.problems} thing${s.problems === 1 ? "" : "s"} in the story` }
  if (!s.counts.sheets_done) return { label: "Next: draw the faces" }
  if (s.counts.done < s.counts.total) return { label: `Next: draw ${s.counts.total - s.counts.done} pictures` }
  if (s.clip_counts.done < s.clip_counts.total) return { label: `Next: make ${s.clip_counts.total - s.clip_counts.done} clips` }
  if (!s.has_cut) return { label: "Next: narrate and cut" }
  return { label: "Next: final edit" }
}

export function CinematicListPage() {
  const list = useApi(() => api.cinematicList(), [])
  const [open, setOpen] = useState(false)

  return (
    <>
      <PageHeader
        title="Cinematic stories"
        description="One story told like a short film, from inside one character's head."
        actions={
          <>
            <Button variant="outline" onClick={() => setOpen(true)}><FileJson /> Import pack</Button>
            <Button asChild><Link to="/cinematic/new"><Plus /> New story</Link></Button>
          </>
        }
      />
      {list.error && <p className="text-sm text-destructive">{list.error}</p>}
      {list.data?.length === 0 && (
        <Card className="items-center gap-3 p-10 text-center text-sm text-muted-foreground">
          <Clapperboard className="size-8" />
          No stories yet. Start one: pick a genre and whose eyes we see through, then write the scenes.
          <Button asChild><Link to="/cinematic/new"><Plus /> New story</Link></Button>
        </Card>
      )}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {list.data?.map((s) => {
          const next = nextStep(s)
          const pct = s.has_final ? 100 : Math.round(100 * (
            (s.shot_total && !s.problems ? 1 : 0) + (s.counts.total ? s.counts.done / s.counts.total : 0) +
            (s.clip_counts.total ? s.clip_counts.done / s.clip_counts.total : 0) + (s.has_cut ? 1 : 0)) / 5)
          return (
            <Link key={s.id} to={`/cinematic/${s.id}`}>
              <Card className="h-full gap-0 overflow-hidden pt-0 transition-colors hover:bg-accent/40">
                <div className="relative flex aspect-video items-center justify-center bg-neutral-900 text-neutral-500">
                  {s.cover ? <img src={s.cover} alt="" className="size-full object-cover" /> : <Clapperboard className="size-8" />}
                  {s.genre && <span className="absolute left-2 top-2 rounded bg-black/60 px-1.5 py-0.5 text-[10px] uppercase text-white">{s.genre}</span>}
                </div>
                <CardContent className="space-y-2 px-4 pt-3">
                  <div className="line-clamp-2 font-semibold">{s.title}</div>
                  <div className="text-xs text-muted-foreground">{s.scenes} scenes · {s.shot_total} shots</div>
                  <Progress value={pct} />
                  <p className={cn("text-xs", next.done ? "text-emerald-600" : "text-primary")}>{next.label}</p>
                </CardContent>
              </Card>
            </Link>
          )
        })}
      </div>
      <ImportDialog open={open} onClose={() => setOpen(false)} />
    </>
  )
}

function ImportDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [text, setText] = useState("")
  const [busy, setBusy] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)
  const nav = useNavigate()

  const importText = async (t: string) => {
    setBusy(true)
    try {
      const r = await api.importCinematic(t)
      toast.success(r.created ? `Imported “${r.title}”` : `Updated “${r.title}”. Pictures already drawn are kept`)
      onClose()
      setText("")
      nav(`/cinematic/${r.id}`)
    } catch (e) {
      toast.error((e as Error).message, { duration: 12000 })
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Import a story pack</DialogTitle>
          <DialogDescription>Paste a story.json or choose the file. Importing a story with the same title updates it and keeps pictures already drawn.</DialogDescription>
        </DialogHeader>
        <Textarea value={text} onChange={(e) => setText(e.target.value)} placeholder='{ "format": "cinematic", "title": "…", "cast": [ … ], "scenes": [ … ] }' className="min-h-56 font-mono text-xs" />
        <div>
          <Button variant="outline" onClick={() => fileRef.current?.click()} disabled={busy}><FileJson /> Choose .json file</Button>
          <input
            ref={fileRef}
            type="file"
            accept="application/json,.json"
            hidden
            onChange={async (e) => {
              const f = e.target.files?.[0]
              e.target.value = ""
              if (f) await importText(await f.text())
            }}
          />
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button onClick={() => importText(text)} disabled={busy || text.trim().length < 2}>{busy ? <Loader2 className="animate-spin" /> : <Upload />} Import</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
