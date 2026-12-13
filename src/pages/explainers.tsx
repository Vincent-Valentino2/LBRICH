import { useRef, useState } from "react"
import { Link, useSearchParams } from "react-router-dom"
import { Bot, Copy, FileJson, FlaskConical, Loader2, Plus, Presentation, Upload } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Progress } from "@/components/ui/progress"
import { Textarea } from "@/components/ui/textarea"
import { PageHeader } from "@/components/layout/app-layout"
import { ChannelPicker } from "@/components/channels/channel-picker"
import { ClaudeWriter } from "@/components/scripts/claude-writer"
import { api, useApi, type Channel } from "@/lib/api"

export function ExplainersPage() {
  const list = useApi(() => api.explainers(), [])
  const channels = useApi(() => api.channels(), [])
  const overview = useApi(() => api.overviewProjects(), [])
  const [params, setParams] = useSearchParams()
  const [open, setOpenState] = useState(params.get("new") === "1")
  const [writing, setWritingState] = useState(params.get("write") === "1")
  const setWriting = (o: boolean) => {
    setWritingState(o)
    if (!o && params.get("write")) setParams({}, { replace: true })
  }
  const setOpen = (o: boolean) => {
    setOpenState(o)
    if (!o && params.get("new")) setParams({}, { replace: true })
  }

  return (
    <>
      <PageHeader
        title="Explainers"
        description="“Every ___ Explained” videos: script JSON in → voice, pictures, 16:9 video, shorts and thumbnail out."
        actions={
          <>
            <Button variant="outline" onClick={async () => {
              const f = await api.explainerFormat()
              navigator.clipboard?.writeText(f.markdown)
              toast.success("Script format copied — paste it into an AI chat to write scripts")
            }}><Copy /> Copy script format</Button>
            <Button variant="outline" asChild><Link to="/explainers/style-lab"><FlaskConical /> Style lab</Link></Button>
            <Button variant="outline" onClick={() => setOpen(true)}><Plus /> Import scripts</Button>
            <Button onClick={() => setWriting(true)}><Bot /> Write with Claude</Button>
          </>
        }
      />
      {list.error && <p className="text-sm text-destructive">{list.error}</p>}
      {list.data?.length === 0 && (
        <Card className="items-center gap-3 p-10 text-center text-sm text-muted-foreground">
          No explainer videos yet. Import one or more script JSON files to start.
          <div className="flex gap-2">
            <Button onClick={() => setWriting(true)}><Bot /> Write with Claude</Button>
            <Button variant="outline" onClick={() => setOpen(true)}><Upload /> Import scripts</Button>
          </div>
        </Card>
      )}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {list.data?.map((p) => {
          const ch = channels.data?.find((c) => c.id === p.channel_id)
          const pct = p.beats ? Math.round((p.pictures / p.beats) * 100) : 0
          const ov = overview.data?.find((o) => o.format === "explainer" && o.id === p.id)
          return (
            <Link key={p.id} to={`/explainers/${p.id}`}>
              <Card className="h-full gap-0 overflow-hidden pt-0 transition-colors hover:bg-accent/40">
                <div className="flex aspect-video items-center justify-center bg-muted text-muted-foreground">
                  {ov?.cover ? <img src={ov.cover} alt="" loading="lazy" className="size-full object-cover" /> : <Presentation className="size-8" />}
                </div>
                <CardContent className="space-y-2 px-4 pt-3">
                  <div className="line-clamp-2 font-semibold">{p.title}</div>
                  <div className="text-xs text-muted-foreground">
                    {p.items} items · {p.beats} beats · {p.langs?.map((l) => l.toUpperCase()).join(" + ")}
                    {ch && <> · <span className="inline-flex items-center gap-1"><span className="size-2 rounded-full" style={{ background: ch.color }} />{ch.name}</span></>}
                  </div>
                  <div className="space-y-1">
                    <div className="flex justify-between text-[11px] text-muted-foreground"><span>Pictures</span><span className="tabular-nums">{p.pictures}/{p.beats}</span></div>
                    <Progress value={pct} />
                  </div>
                  {p.status?.blockers?.length ? (
                    <p className="text-[11px] text-amber-600">{p.status.blockers[0]}{p.status.blockers.length > 1 ? ` (+${p.status.blockers.length - 1})` : ""}</p>
                  ) : (
                    <p className="text-[11px] text-emerald-600">Ready to render</p>
                  )}
                </CardContent>
              </Card>
            </Link>
          )
        })}
      </div>
      <WriteDialog open={writing} channels={channels.data ?? []} onClose={() => setWriting(false)} />
      <ImportDialog open={open} channels={channels.data ?? []} onClose={() => setOpen(false)} onDone={list.refresh} />
    </>
  )
}

function ImportDialog({ open, channels, onClose, onDone }: { open: boolean; channels: Channel[]; onClose: () => void; onDone: () => void }) {
  const [text, setText] = useState("")
  const [channel, setChannel] = useState<Channel | null>(null)
  const [busy, setBusy] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)

  const importText = async (t: string, source = "") => {
    setBusy(true)
    try {
      const res = await api.importExplainers(t, channel?.id ?? null, source)
      toast.success(`Imported ${res.length} video${res.length === 1 ? "" : "s"}`)
      onDone()
      onClose()
      setText("")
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
          <DialogTitle>Import explainer scripts</DialogTitle>
          <DialogDescription>Paste script JSON (one video or a list), or choose .json files. A script with the same title updates that video and keeps pictures of unchanged beats.</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1.5">
            <Label>Channel</Label>
            <ChannelPicker channels={channels} value={channel?.id} onChange={setChannel} className="w-full" />
          </div>
          <Textarea value={text} onChange={(e) => setText(e.target.value)} placeholder='{ "video_title": "Every … Explained", "items": [ … ] }' className="min-h-56 font-mono text-xs" />
          <Button variant="outline" onClick={() => fileRef.current?.click()} disabled={busy}><FileJson /> Choose .json files</Button>
          <input
            ref={fileRef}
            type="file"
            accept="application/json,.json"
            multiple
            hidden
            onChange={async (e) => {
              const files = [...(e.target.files ?? [])]
              e.target.value = ""
              for (const f of files) await importText(await f.text(), f.name)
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

/** Brief → Claude's questions → the script, imported as a new explainer. */
function WriteDialog({ open, channels, onClose }: { open: boolean; channels: Channel[]; onClose: () => void }) {
  const saved = (() => { try { return JSON.parse(localStorage.getItem("lbrich.writer.explainer.brief") ?? "{}") } catch { return {} } })()
  const [channel, setChannel] = useState<Channel | null>(null)
  const [topic, setTopic] = useState<string>(saved.topic ?? "")
  const [items, setItems] = useState<string>(saved.items ?? "")
  const [langs, setLangs] = useState<string>(saved.langs ?? "en+id")
  const [minutes, setMinutes] = useState<number>(saved.minutes ?? 10)
  const [notes, setNotes] = useState<string>(saved.notes ?? "")
  const [intro, setIntro] = useState<string>(saved.intro ?? "hook")
  const keep = (patch: Record<string, unknown>) => // autosave the brief so closing the dialog loses nothing
    localStorage.setItem("lbrich.writer.explainer.brief", JSON.stringify({ topic, items, langs, minutes, notes, intro, ...patch }))
  const ch = channel ?? channels.find((c) => c.id === saved.channel_id) ?? null

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Write an explainer with Claude</DialogTitle>
          <DialogDescription>Tell Claude what the video is about. It asks a few questions, then writes the script and it's imported here.</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5 sm:col-span-2">
              <Label>Video</Label>
              <Input value={topic} onChange={(e) => { setTopic(e.target.value); keep({ topic: e.target.value }) }}
                placeholder="e.g. Every Horror Villain Explained (or leave empty and Claude suggests one for the channel)" />
            </div>
            <div className="space-y-1.5">
              <Label>Channel</Label>
              <ChannelPicker channels={channels} value={ch?.id} onChange={(c) => { setChannel(c); keep({ channel_id: c?.id }) }} className="w-full" />
            </div>
            <div className="space-y-1.5">
              <Label>Languages</Label>
              <Select value={langs} onValueChange={(v) => { setLangs(v); keep({ langs: v }) }}>
                <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="en+id">English + Indonesian</SelectItem>
                  <SelectItem value="en">English only</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>Items <span className="font-normal text-muted-foreground">· how many in the list</span></Label>
              <Input value={items} inputMode="numeric" onChange={(e) => { setItems(e.target.value); keep({ items: e.target.value }) }} placeholder="Claude decides (8–15 is typical)" />
            </div>
            <div className="space-y-1.5">
              <Label>Length <span className="font-normal text-muted-foreground">· minutes</span></Label>
              <Input type="number" min={2} max={40} value={minutes} onChange={(e) => { const v = Number(e.target.value) || 10; setMinutes(v); keep({ minutes: v }) }} />
            </div>
            <div className="space-y-1.5">
              <Label>Intro</Label>
              <Select value={intro} onValueChange={(v) => { setIntro(v); keep({ intro: v }) }}>
                <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="hook">Short hook intro (5–15 s)</SelectItem>
                  <SelectItem value="none">No intro: start at #1</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5 sm:col-span-2">
              <Label>Notes for Claude <span className="font-normal text-muted-foreground">· optional</span></Label>
              <Textarea className="min-h-16" value={notes} onChange={(e) => { setNotes(e.target.value); keep({ notes: e.target.value }) }}
                placeholder="e.g. funny but not silly, must include Pennywise, end with the scariest one" />
            </div>
          </div>
          <ClaudeWriter format="explainer" ready={!!ch} notReadyText="Pick the channel it's for."
            build={() => ({ channel_id: ch?.id ?? null, brief: { topic, items: Number(items) || null, langs, minutes, notes, intro } })} />
        </div>
      </DialogContent>
    </Dialog>
  )
}
