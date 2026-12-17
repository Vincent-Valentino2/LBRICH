import { useMemo, useState } from "react"
import { Link, useNavigate, useSearchParams } from "react-router-dom"
import { CalendarPlus, Check, ChevronLeft, ChevronRight, GripVertical, Lightbulb, Plus, Smartphone, Trash2, Tv } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { PageHeader } from "@/components/layout/app-layout"
import { ChannelPicker } from "@/components/channels/channel-picker"
import { FORMAT_LABEL } from "@/components/projects/project-bits"
import { needsAction, PUBLISH_STYLE, PublishLine } from "@/components/content/publish-state"
import { api, useApi, type Channel, type Content, type Idea, type ProjectFormat } from "@/lib/api"
import { nicheById } from "@/lib/presets"
import { cn } from "@/lib/utils"

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
const FORMATS: ProjectFormat[] = ["explainer", "cinematic", "lofi"]
const DEFAULT_HOUR = 18

const dateKey = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`
const formatOf = (c: Content): ProjectFormat => (c.kind.startsWith("explainer") ? "explainer" : c.kind.startsWith("cinematic") ? "cinematic" : "lofi")
const isShort = (c: Content) => c.kind.endsWith("_short")
/** "2026-12-20" + an optional time from an existing date -> ISO, in local time. */
function atDay(day: string, keepTimeOf?: string | null) {
  const t = keepTimeOf ? new Date(keepTimeOf) : null
  const [y, m, d] = day.split("-").map(Number)
  return new Date(y, m - 1, d, t ? t.getHours() : DEFAULT_HOUR, t ? t.getMinutes() : 0).toISOString()
}
/** Where "start this idea" goes, with the title carried along. */
function startHref(i: Idea) {
  const t = encodeURIComponent(i.title)
  return i.format === "cinematic" ? `/cinematic/new?title=${t}` : i.format === "lofi" ? `/create/lofi?theme=${t}` : "/explainers?new=1"
}

type Drag = { kind: "content"; id: string } | { kind: "idea"; id: string }

/** Schedule finished videos on a calendar, and keep a backlog of ideas to make next. */
export function PlannerPage() {
  const nav = useNavigate()
  const content = useApi(() => api.content(), [])
  const ideas = useApi(() => api.ideas(), [])
  const channels = useApi(() => api.channels(), [])
  // The month shown lives in the URL (?month=2026-12), so Back from a video returns to the same month.
  const [params, setParams] = useSearchParams()
  const cursor = useMemo(() => {
    const m = /^(\d{4})-(\d{2})$/.exec(params.get("month") ?? "")
    const d = new Date()
    return m ? new Date(Number(m[1]), Number(m[2]) - 1, 1) : new Date(d.getFullYear(), d.getMonth(), 1)
  }, [params])
  const setCursor = (d: Date) => {
    const next = new URLSearchParams(params)
    next.set("month", `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`)
    setParams(next, { replace: true })
  }
  const [drag, setDrag] = useState<Drag | null>(null)
  const [over, setOver] = useState<string | null>(null)
  const [scheduling, setScheduling] = useState<Content | null>(null)
  const [ideaOpen, setIdeaOpen] = useState<Idea | "new" | null>(null)

  const offset = (cursor.getDay() + 6) % 7 // Monday first
  const days = Array.from({ length: 42 }, (_, i) => new Date(cursor.getFullYear(), cursor.getMonth(), 1 - offset + i))
  const today = new Date()
  const todayKey = dateKey(today)

  const all = content.data ?? []
  const byDay = useMemo(() => {
    const m: Record<string, Content[]> = {}
    for (const c of all) {
      const when = c.status === "published" ? c.published_at ?? c.scheduled_at : c.scheduled_at
      if (!when || !["scheduled", "published"].includes(c.status)) continue
      const k = dateKey(new Date(when))
      ;(m[k] ??= []).push(c)
    }
    for (const k in m) m[k].sort((a, b) => (a.scheduled_at ?? "").localeCompare(b.scheduled_at ?? ""))
    return m
  }, [all])
  const ideasByDay = useMemo(() => {
    const m: Record<string, Idea[]> = {}
    for (const i of ideas.data ?? []) if (i.target_date && !i.started) (m[i.target_date] ??= []).push(i)
    return m
  }, [ideas.data])
  const ready = all.filter((c) => c.status === "ready").sort((a, b) => b.created_at.localeCompare(a.created_at))
  const openIdeas = (ideas.data ?? []).filter((i) => !i.started)
  const stuck = all.filter((c) => c.status === "scheduled" && needsAction(c))

  const schedule = async (c: Content, iso: string) => {
    if (new Date(iso) < new Date()) return toast.error("That time has passed. Pick today or later")
    try {
      const n = await api.updateContent(c.id, { scheduled_at: iso })
      content.refresh()
      const when = new Date(iso).toLocaleString(undefined, { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })
      if (needsAction(n)) toast.warning(`Scheduled for ${when}, but it can't go out on its own: ${n.publish?.problem}`, { duration: 10000 })
      else toast.success(`“${c.title}” goes out ${when}. ${n.publish?.state === "queued" ? "It uploads to YouTube in a few minutes." : ""}`)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  const unschedule = async (c: Content) => {
    await api.updateContent(c.id, { clear_schedule: true })
    content.refresh()
    toast(`“${c.title}” is back in Ready to schedule`)
  }
  const setIdeaDate = async (i: Idea, day: string | null) => {
    await api.updateIdea(i.id, { target_date: day ?? "" })
    ideas.refresh()
  }

  const drop = async (day: string) => {
    const d = drag
    setDrag(null)
    setOver(null)
    if (!d) return
    if (d.kind === "content") {
      const c = all.find((x) => x.id === d.id)
      if (c) await schedule(c, atDay(day, c.scheduled_at))
    } else {
      const i = ideas.data?.find((x) => x.id === d.id)
      if (i) await setIdeaDate(i, day)
    }
  }

  const chip = (c: Content) => {
    const N = nicheById(formatOf(c))
    const pub = c.status === "published"
    return (
      <div key={c.id} draggable={!pub} onDragStart={() => setDrag({ kind: "content", id: c.id })} onDragEnd={() => setDrag(null)}
        className={cn("group flex items-center gap-1 rounded bg-gradient-to-r px-1.5 py-0.5 text-[11px] text-white", N.gradient, pub ? "opacity-60" : "cursor-grab")}>
        {!pub && c.publish && <span title={c.publish.problem ?? c.publish.label} className={cn("size-2 shrink-0 rounded-full ring-1 ring-white/70", PUBLISH_STYLE[c.publish.state].dot)} />}
        <Link to={`/content?open=${c.id}`} title={`${c.title}\n${c.publish?.label ?? ""}`} className="min-w-0 flex-1 truncate">
          {pub ? <Check className="mr-0.5 inline size-3" /> : isShort(c) ? <Smartphone className="mr-0.5 inline size-3" /> : <Tv className="mr-0.5 inline size-3" />}
          {new Date((pub ? c.published_at : c.scheduled_at) ?? c.scheduled_at!).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })} {c.title}
        </Link>
        {!pub && (
          <button type="button" aria-label="Unschedule" title="Unschedule" onClick={() => unschedule(c)} className="hidden rounded hover:bg-white/20 group-hover:block">
            <Trash2 className="size-3" />
          </button>
        )}
      </div>
    )
  }

  return (
    <>
      <PageHeader
        title="Planner"
        description="Drag finished videos onto a day to schedule them. Keep ideas for what to make next."
        actions={<Button onClick={() => setIdeaOpen("new")}><Plus /> Add idea</Button>}
      />
      <div className="grid gap-6 xl:grid-cols-[1fr_320px]">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>{cursor.toLocaleDateString(undefined, { month: "long", year: "numeric" })}</CardTitle>
            <div className="flex gap-1">
              <Button variant="outline" size="icon" aria-label="Previous month" onClick={() => setCursor(new Date(cursor.getFullYear(), cursor.getMonth() - 1, 1))}><ChevronLeft /></Button>
              <Button variant="outline" onClick={() => setCursor(new Date(today.getFullYear(), today.getMonth(), 1))}>Today</Button>
              <Button variant="outline" size="icon" aria-label="Next month" onClick={() => setCursor(new Date(cursor.getFullYear(), cursor.getMonth() + 1, 1))}><ChevronRight /></Button>
            </div>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-7 overflow-hidden rounded-lg border text-sm">
              {WEEKDAYS.map((w) => <div key={w} className="border-b bg-muted/50 p-2 text-center text-xs font-medium text-muted-foreground">{w}</div>)}
              {days.map((d) => {
                const k = dateKey(d)
                const past = k < todayKey
                const inMonth = d.getMonth() === cursor.getMonth()
                return (
                  <div key={k}
                    onDragOver={(e) => { if (drag && !(past && drag.kind === "content")) { e.preventDefault(); setOver(k) } }}
                    onDragLeave={() => setOver((o) => (o === k ? null : o))}
                    onDrop={(e) => { e.preventDefault(); void drop(k) }}
                    className={cn("min-h-28 border-r border-b p-1.5 transition-colors [&:nth-child(7n)]:border-r-0",
                      !inMonth && "bg-muted/30 text-muted-foreground", past && "bg-muted/20",
                      over === k && "bg-primary/10 ring-2 ring-inset ring-primary")}>
                    <div className={cn("mb-1 flex size-6 items-center justify-center rounded-full text-xs", k === todayKey && "bg-primary font-semibold text-primary-foreground")}>{d.getDate()}</div>
                    <div className="space-y-1">
                      {byDay[k]?.map(chip)}
                      {ideasByDay[k]?.map((i) => (
                        <button key={i.id} type="button" draggable onDragStart={() => setDrag({ kind: "idea", id: i.id })} onDragEnd={() => setDrag(null)}
                          onClick={() => setIdeaOpen(i)} title={`Idea: ${i.title}`}
                          className="flex w-full cursor-grab items-center gap-1 truncate rounded border border-dashed border-amber-500/70 px-1.5 py-0.5 text-left text-[11px] text-amber-700 dark:text-amber-300">
                          <Lightbulb className="size-3 shrink-0" /><span className="truncate">{i.title}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                )
              })}
            </div>
            <div className="mt-3 flex flex-wrap gap-3 text-xs text-muted-foreground">
              <span className="inline-flex items-center gap-1"><Tv className="size-3" /> Long video</span>
              <span className="inline-flex items-center gap-1"><Smartphone className="size-3" /> Short</span>
              <span className="inline-flex items-center gap-1"><Check className="size-3" /> Published</span>
              <span className="inline-flex items-center gap-1"><Lightbulb className="size-3 text-amber-500" /> Idea target date</span>
              <span className="inline-flex items-center gap-1"><span className="size-2 rounded-full bg-emerald-500" /> Will go out on its own</span>
              <span className="inline-flex items-center gap-1"><span className="size-2 rounded-full bg-amber-500" /> Needs you</span>
              <span>Dropped videos go out at {DEFAULT_HOUR}:00. Signed-in YouTube channels upload by themselves; YouTube makes them public on time.</span>
            </div>
          </CardContent>
        </Card>

        <div className="space-y-6">
          {stuck.length > 0 && (
            <Card className="gap-3 border-amber-500/40 bg-amber-500/5">
              <CardHeader>
                <CardTitle className="text-base">Needs you <span className="text-sm font-normal text-muted-foreground">{stuck.length}</span></CardTitle>
                <CardDescription>Scheduled, but these can't go out on their own yet.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {stuck.map((c) => (
                  <div key={c.id} className="space-y-1">
                    <Link to={`/content?open=${c.id}`} className="line-clamp-1 text-sm font-medium hover:underline">{c.title}</Link>
                    <PublishLine c={c} onChanged={() => content.refresh()} />
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
          <Card className="gap-3">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base"><CalendarPlus className="size-4" /> Ready to schedule <span className="text-sm font-normal text-muted-foreground">{ready.length}</span></CardTitle>
              <CardDescription>Finished videos with no date yet. Drag one onto a day, or click to pick a time.</CardDescription>
            </CardHeader>
            <CardContent className="max-h-[28rem] space-y-1 overflow-auto">
              {content.data && ready.length === 0 && <p className="text-sm text-muted-foreground">Everything finished is scheduled.</p>}
              {ready.map((c) => (
                <div key={c.id} draggable onDragStart={() => setDrag({ kind: "content", id: c.id })} onDragEnd={() => setDrag(null)}
                  onClick={() => setScheduling(c)}
                  className="flex cursor-grab items-center gap-2 rounded-md p-1.5 hover:bg-accent active:cursor-grabbing">
                  <GripVertical className="size-3.5 shrink-0 text-muted-foreground" />
                  <div className={cn("shrink-0 overflow-hidden rounded bg-muted", isShort(c) ? "aspect-[9/16] w-7" : "aspect-video w-14")}>
                    {c.thumbnail_url && <img src={c.thumbnail_url} alt="" className="size-full object-cover" />}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm">{c.title}</div>
                    <div className="text-[11px] text-muted-foreground">{FORMAT_LABEL[formatOf(c)]} · {isShort(c) ? "Short" : "Long"}</div>
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>

          <Card className="gap-3">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base"><Lightbulb className="size-4" /> Ideas <span className="text-sm font-normal text-muted-foreground">{openIdeas.length}</span></CardTitle>
              <CardDescription>What to make next. Drag onto a day to set a target date.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-1">
              {ideas.data && openIdeas.length === 0 && <p className="text-sm text-muted-foreground">No ideas yet.</p>}
              {openIdeas.map((i) => {
                const N = nicheById(i.format)
                return (
                  <div key={i.id} draggable onDragStart={() => setDrag({ kind: "idea", id: i.id })} onDragEnd={() => setDrag(null)}
                    className="group flex cursor-grab items-center gap-2 rounded-md p-1.5 hover:bg-accent">
                    <span className={cn("flex size-7 shrink-0 items-center justify-center rounded-md bg-gradient-to-br text-white", N.gradient)}><N.icon className="size-3.5" /></span>
                    <button type="button" onClick={() => setIdeaOpen(i)} className="min-w-0 flex-1 text-left">
                      <div className="truncate text-sm">{i.title}</div>
                      <div className="text-[11px] text-muted-foreground">
                        {FORMAT_LABEL[i.format]}{i.target_date ? ` · by ${new Date(`${i.target_date}T12:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" })}` : ""}
                      </div>
                    </button>
                    <Button size="sm" variant="outline" className="h-7" onClick={async () => {
                      await api.updateIdea(i.id, { started: true })
                      nav(startHref(i))
                    }}>Start</Button>
                  </div>
                )
              })}
            </CardContent>
          </Card>
        </div>
      </div>

      <ScheduleDialog item={scheduling} onClose={() => setScheduling(null)} onSchedule={(iso) => { if (scheduling) void schedule(scheduling, iso); setScheduling(null) }} />
      <IdeaDialog idea={ideaOpen} channels={channels.data ?? null} onClose={() => setIdeaOpen(null)} onSaved={() => { ideas.refresh(); setIdeaOpen(null) }} />
    </>
  )
}

function ScheduleDialog({ item, onClose, onSchedule }: { item: Content | null; onClose: () => void; onSchedule: (iso: string) => void }) {
  const tomorrow = new Date(Date.now() + 86400000)
  const [when, setWhen] = useState(`${dateKey(tomorrow)}T${DEFAULT_HOUR}:00`)
  return (
    <Dialog open={!!item} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Schedule</DialogTitle>
          <DialogDescription className="line-clamp-2">{item?.title}</DialogDescription>
        </DialogHeader>
        <div className="space-y-2">
          <Label htmlFor="when">Goes out</Label>
          <Input id="when" type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
          <p className="text-xs text-muted-foreground">Uploading and posting is done from the video in Finished videos.</p>
        </div>
        <DialogFooter>
          <Button variant="outline" asChild><Link to={`/content?open=${item?.id}`}>Open video</Link></Button>
          <Button disabled={!when} onClick={() => onSchedule(new Date(when).toISOString())}><CalendarPlus /> Schedule</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function IdeaDialog({ idea, channels, onClose, onSaved }: { idea: Idea | "new" | null; channels: Channel[] | null; onClose: () => void; onSaved: () => void }) {
  const editing = idea && idea !== "new" ? idea : null
  const [title, setTitle] = useState("")
  const [format, setFormat] = useState<ProjectFormat>("explainer")
  const [notes, setNotes] = useState("")
  const [date, setDate] = useState("")
  const [channel, setChannel] = useState<string | null>(null)
  const [loadedFor, setLoadedFor] = useState<string | null>(null)
  const key = idea === "new" ? "new" : idea?.id ?? null
  if (key !== loadedFor) {
    setLoadedFor(key)
    setTitle(editing?.title ?? "")
    setFormat(editing?.format ?? "explainer")
    setNotes(editing?.notes ?? "")
    setDate(editing?.target_date ?? "")
    setChannel(editing?.channel_id ?? null)
  }

  const save = async () => {
    try {
      const body = { title: title.trim(), format, notes, target_date: date || null, channel_id: channel }
      if (editing) await api.updateIdea(editing.id, { ...body, target_date: date || "" } as Partial<Idea>)
      else await api.addIdea(body)
      toast.success(editing ? "Idea saved" : "Idea added")
      onSaved()
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  return (
    <Dialog open={!!idea} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader><DialogTitle>{editing ? "Idea" : "New idea"}</DialogTitle></DialogHeader>
        <div className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="idea-title">What's the video?</Label>
            <Input id="idea-title" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Every forgotten war explained" />
          </div>
          <div className="space-y-1.5">
            <Label>Format</Label>
            <div className="grid grid-cols-3 gap-2">
              {FORMATS.map((f) => {
                const N = nicheById(f)
                return (
                  <button key={f} type="button" onClick={() => setFormat(f)}
                    className={cn("flex items-center gap-2 rounded-lg border p-2 text-sm", format === f && "border-primary bg-primary/5 ring-1 ring-primary")}>
                    <span className={cn("flex size-6 items-center justify-center rounded bg-gradient-to-br text-white", N.gradient)}><N.icon className="size-3.5" /></span>
                    {FORMAT_LABEL[f]}
                  </button>
                )
              })}
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="idea-date">Target date <span className="font-normal text-muted-foreground">· optional</span></Label>
              <Input id="idea-date" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label>Channel</Label>
              <ChannelPicker channels={channels} value={channel ?? undefined} onChange={(c) => setChannel(c?.id ?? null)} className="w-full" />
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="idea-notes">Notes</Label>
            <Textarea id="idea-notes" value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Angle, sources, hook…" className="min-h-20" />
          </div>
        </div>
        <DialogFooter>
          {editing && (
            <Button variant="ghost" className="mr-auto text-destructive hover:text-destructive" onClick={async () => { await api.deleteIdea(editing.id); toast("Idea deleted"); onSaved() }}>
              <Trash2 /> Delete
            </Button>
          )}
          {editing && <Button variant="outline" asChild><Link to={startHref(editing)} onClick={() => api.updateIdea(editing.id, { started: true })}>Start making it</Link></Button>}
          <Button disabled={!title.trim()} onClick={save}>{editing ? "Save" : "Add idea"}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
