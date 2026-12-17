import { useMemo, useState } from "react"
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom"
import { canGoBack } from "@/lib/nav"
import { ArrowRight, CalendarClock, Clock, FolderOpen, HardDrive, Play, RotateCcw, Search, Send, Smartphone, Trash2, Tv, Video } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Card, CardContent } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Badge } from "@/components/ui/badge"
import { PageHeader } from "@/components/layout/app-layout"
import { ContentDetail } from "@/components/content/content-detail"
import { PublishLine } from "@/components/content/publish-state"
import { CONTENT_STATUS, STATUS_ORDER, fmtBytes, fmtLength } from "@/components/content/content-meta"
import { api, useApi, type Content, type OverviewProject, type ProjectFormat } from "@/lib/api"
import { FORMAT_LABEL } from "@/components/projects/project-bits"
import { nicheById } from "@/lib/presets"
import { MOODS, moodById } from "@/lib/lofi"
import { cn } from "@/lib/utils"

const formatOf = (c: Content): ProjectFormat => (c.kind.startsWith("explainer") ? "explainer" : c.kind.startsWith("cinematic") ? "cinematic" : "lofi")
const isShort = (c: Content) => c.kind.endsWith("_short")

const SORTS = {
  newest: (a: Content, b: Content) => b.created_at.localeCompare(a.created_at),
  oldest: (a: Content, b: Content) => a.created_at.localeCompare(b.created_at),
  longest: (a: Content, b: Content) => b.duration_sec - a.duration_sec,
  largest: (a: Content, b: Content) => b.size_bytes - a.size_bytes,
}

const LANG_ORDER = ["en", "id", ""]
const LANG_LABEL: Record<string, string> = { en: "English", id: "Indonesian" }
/** A video's language from its file name (…-en.mp4 / …-id.mp4); "" when it doesn't say. */
function langOf(c: Content): string {
  return c.video_url?.match(/-(en|id)\.(mp4|mov|webm)(\?|$)/)?.[1] ?? ""
}

export function ContentPage() {
  const [params, setParams] = useSearchParams()
  const location = useLocation()
  const navigate = useNavigate()
  const status = params.get("status") ?? "all"
  const mood = params.get("mood") ?? "all"
  const openId = params.get("open")
  const format = params.get("format") ?? "all"
  const length = params.get("length") ?? "all"
  const project = params.get("project")
  const overview = useApi(() => api.overviewProjects(), [])
  const projectOf = (pid: string): OverviewProject | undefined => overview.data?.find((o) => o.content_project_id === pid)
  const [q, setQ] = useState("")
  const [sort, setSort] = useState<keyof typeof SORTS>("newest")

  const channel = params.get("channel") ?? "all"
  const brand = params.get("brand")
  const brands = useApi(() => api.brands(), [])
  const brandName = brands.data?.find((b) => b.id === brand)?.name
  const channels = useApi(() => api.channels(), [])
  const inBin = status === "bin"
  const list = useApi(
    () =>
      api.content({
        status: status === "all" || inBin ? undefined : status,
        mood: mood === "all" || format !== "lofi" ? undefined : mood,
        channel: channel === "all" ? undefined : channel,
        brand: brand ?? undefined,
        bin: inBin ? "true" : undefined,
      }),
    [status, mood, channel, brand],
  )
  const [confirm, setConfirm] = useState<{ kind: "one"; item: Content } | { kind: "all" } | null>(null)

  const refreshAll = () => {
    list.refresh()
    stats.refresh()
  }
  const moveToBin = async (c: Content) => {
    try {
      await api.deleteContent(c.id)
      refreshAll()
      toast("Moved to recycle bin", {
        action: { label: "Undo", onClick: () => api.restoreContent(c.id).then(refreshAll) },
      })
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  const restore = async (c: Content) => {
    await api.restoreContent(c.id)
    refreshAll()
    toast.success("Restored")
  }
  const purge = async () => {
    if (!confirm) return
    try {
      if (confirm.kind === "one") await api.deleteContent(confirm.item.id, true)
      else await api.emptyBin()
      toast(confirm.kind === "one" ? "Deleted for good" : "Recycle bin emptied")
      setConfirm(null)
      refreshAll()
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  const stats = useApi(() => api.contentStats(), [list.data])
  const [local, setLocal] = useState<Record<string, Content>>({})

  const items = useMemo(
    () =>
      (list.data ?? [])
        .map((c) => local[c.id] ?? c)
        .filter((c) => c.title.toLowerCase().includes(q.toLowerCase()))
        .filter((c) => format === "all" || formatOf(c) === format)
        .filter((c) => length === "all" || (length === "short") === isShort(c))
        .filter((c) => !project || c.project_id === project)
        .sort(SORTS[sort]),
    [list.data, local, q, sort, format, length, project],
  )
  /** Videos grouped by the project that made them, in the order of each group's first video. */
  const groups = useMemo(() => {
    const m = new Map<string, Content[]>()
    for (const c of items) m.set(c.project_id, [...(m.get(c.project_id) ?? []), c])
    return [...m.entries()]
  }, [items])
  const shortCount = (list.data ?? []).filter(isShort).length
  const open = openId ? (local[openId] ?? list.data?.find((c) => c.id === openId) ?? null) : null

  const set = (key: string, value: string | null) => {
    const next = new URLSearchParams(params)
    if (!value || value === "all") next.delete(key)
    else next.set(key, value)
    // Opening a video from this list marks it, so closing it stays here; filter changes keep that mark.
    const inPage = key === "open" ? !!value : (location.state as { inPage?: boolean } | null)?.inPage
    setParams(next, { replace: true, state: inPage ? { inPage: true } : undefined })
  }
  /** Close the open video: back to where it was opened from (Planner, Dashboard…), else to this list. */
  const closeOpen = () => {
    const openedHere = (location.state as { inPage?: boolean } | null)?.inPage
    if (!openedHere && canGoBack()) navigate(-1)
    else set("open", null)
  }

  const s = stats.data
  const tiles = [
    { label: "Videos", value: s ? String(s.total) : "—", icon: Video },
    { label: "Total runtime", value: s ? fmtLength(s.total_duration_sec) : "—", icon: Clock },
    { label: "Scheduled", value: s ? String(s.by_status.scheduled ?? 0) : "—", icon: CalendarClock },
    { label: "Published", value: s ? String(s.by_status.published ?? 0) : "—", icon: Send },
    { label: "Storage", value: s ? fmtBytes(s.total_size_bytes) : "—", icon: HardDrive },
  ]

  const renderCard = (c: Content, vertical: boolean) => {
          const m = c.mood_id ? moodById(c.mood_id) : null
          const ch = channels.data?.find((x) => x.id === c.channel_id)
          return (
            <div key={c.id} className="group relative">
            <button type="button" onClick={() => !inBin && set("open", c.id)} className={cn("w-full text-left", inBin && "cursor-default opacity-75")}>
              <div className={cn("relative overflow-hidden rounded-[var(--radius)] border bg-muted", vertical ? "aspect-[9/16]" : "aspect-video")}>
                {c.thumbnail_url && <img src={c.thumbnail_url} alt="" loading="lazy" className="size-full object-cover transition-transform group-hover:scale-[1.02]" />}
                <Badge variant="secondary" className={cn("absolute top-2 left-2 border-0 backdrop-blur", CONTENT_STATUS[c.status].className)}>
                  {CONTENT_STATUS[c.status].label}
                </Badge>
                <span className="absolute right-2 bottom-2 rounded bg-black/70 px-1.5 text-xs text-white tabular-nums">{fmtLength(c.duration_sec)}</span>
                <span className={cn("absolute inset-0 flex items-center justify-center opacity-0 transition-opacity group-hover:opacity-100", inBin && "hidden")}>
                  <span className="flex size-12 items-center justify-center rounded-full bg-primary text-primary-foreground shadow-lg">
                    <Play className="size-5 translate-x-px fill-current" />
                  </span>
                </span>
              </div>
              <div className="mt-2 flex items-center gap-1.5 text-xs text-muted-foreground">
                {ch ? (
                  <><span className="size-2 rounded-full" style={{ background: ch.color }} /> {ch.name}</>
                ) : (
                  <span className="italic">No channel</span>
                )}
              </div>
              <div className={cn("line-clamp-2 font-medium", vertical ? "text-xs" : "text-sm")}>{c.title}</div>
              <div className="mt-0.5 text-xs text-muted-foreground">
                {m ? `${m.emoji} ${m.name} · ` : ""}
                {c.tracklist.length ? `${c.tracklist.length} tracks · ` : ""}{fmtBytes(c.size_bytes)} ·{" "}
                {c.status === "scheduled" && c.scheduled_at
                  ? `goes live ${new Date(c.scheduled_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}`
                  : new Date(c.created_at).toLocaleDateString(undefined, { dateStyle: "medium" })}
              </div>
              {c.status === "scheduled" && <div className="mt-1"><PublishLine c={c} compact /></div>}
            </button>
            {inBin ? (
              <div className="mt-2 flex gap-2">
                <Button size="sm" variant="outline" onClick={() => restore(c)}><RotateCcw /> Restore</Button>
                <Button size="sm" variant="ghost" className="text-destructive hover:text-destructive" onClick={() => setConfirm({ kind: "one", item: c })}>
                  <Trash2 /> Delete forever
                </Button>
              </div>
            ) : (
              <Button
                variant="secondary"
                size="icon"
                aria-label={`Move ${c.title} to recycle bin`}
                className="absolute top-2 right-2 size-8 transition-opacity sm:opacity-0 sm:group-hover:opacity-100 sm:focus-visible:opacity-100"
                onClick={() => moveToBin(c)}
              >
                <Trash2 />
              </Button>
            )}
            </div>
          )
  }

  return (
    <>
      <PageHeader title="Finished videos" description="Rendered videos ready to review, schedule and publish. Still editing? See Projects." />

      <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-5">
        {tiles.map((t) => (
          <Card key={t.label} className="gap-1 py-3">
            <CardContent className="px-4">
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                {t.label}
                <t.icon className="size-3.5" />
              </div>
              <div className="mt-1 text-xl font-semibold tabular-nums">{t.value}</div>
            </CardContent>
          </Card>
        ))}
      </div>

      <div className="mb-4 inline-flex rounded-lg border bg-muted p-1">
        {([["all", "All videos", Video], ["long", "Long videos", Tv], ["short", "Shorts", Smartphone]] as const).map(([k, label, Icon]) => (
          <button key={k} type="button" onClick={() => set("length", k)}
            className={cn("flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm transition-colors", length === k ? "bg-background font-medium shadow-sm" : "text-muted-foreground hover:text-foreground")}>
            <Icon className="size-4" /> {label}
            {k === "short" && shortCount > 0 && <span className="text-xs opacity-70">{shortCount}</span>}
          </button>
        ))}
      </div>

      {project && (
        <Card className="mb-4 flex-row items-center gap-3 px-4 py-3 text-sm">
          <span className="flex-1">Videos from <span className="font-medium">{projectOf(project)?.title ?? project}</span> only</span>
          {projectOf(project) && <Button size="sm" variant="outline" asChild><Link to={projectOf(project)!.href}>Open project <ArrowRight /></Link></Button>}
          <Button size="sm" variant="ghost" onClick={() => set("project", null)}>Show all</Button>
        </Card>
      )}

      <div className="mb-4 flex flex-wrap gap-1.5">
        {(["all", ...STATUS_ORDER] as const).map((st) => (
          <button
            key={st}
            type="button"
            onClick={() => set("status", st)}
            className={cn(
              "rounded-full border px-3 py-1 text-sm transition-colors",
              status === st ? "border-primary bg-primary text-primary-foreground" : "hover:bg-accent",
            )}
          >
            {st === "all" ? "All" : CONTENT_STATUS[st].label}
            {s && st !== "all" && s.by_status[st] ? <span className="ml-1.5 opacity-70">{s.by_status[st]}</span> : null}
          </button>
        ))}
        <button
          type="button"
          onClick={() => set("status", "bin")}
          className={cn(
            "ml-auto flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm transition-colors",
            inBin ? "border-destructive bg-destructive text-white" : "hover:bg-accent",
          )}
        >
          <Trash2 className="size-3.5" /> Recycle bin
          {s?.in_bin ? <span className="opacity-70">{s.in_bin}</span> : null}
        </button>
      </div>

      {brand && (
        <div className="mb-4 flex items-center gap-2 text-sm">
          Showing <span className="font-medium">{brandName ?? "one brand"}</span> only
          <Button size="sm" variant="ghost" onClick={() => set("brand", null)}>Show all</Button>
        </div>
      )}

      {inBin && (
        <Card className="mb-4 flex-row items-center gap-3 px-4 py-3 text-sm text-muted-foreground">
          <span className="flex-1">
            Videos here are hidden everywhere but their files are kept. Restore them, or delete them for good to free the space.
          </span>
          <Button variant="destructive" size="sm" disabled={!list.data?.length} onClick={() => setConfirm({ kind: "all" })}>
            <Trash2 /> Empty bin
          </Button>
        </Card>
      )}

      <div className="mb-4 flex flex-col gap-2 sm:flex-row">
        <div className="relative flex-1">
          <Search className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input className="pl-8" placeholder="Search titles…" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <Select value={channel} onValueChange={(v) => set("channel", v)}>
          <SelectTrigger className="sm:w-48"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All channels</SelectItem>
            <SelectItem value="none">No channel</SelectItem>
            {channels.data?.map((c) => (
              <SelectItem key={c.id} value={c.id}><span className="size-2 rounded-full" style={{ background: c.color }} /> {c.name}</SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={format} onValueChange={(v) => { set("format", v); if (v !== "lofi") set("mood", null) }}>
          <SelectTrigger className="sm:w-40"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All formats</SelectItem>
            {(["explainer", "cinematic", "lofi"] as const).map((f) => <SelectItem key={f} value={f}>{FORMAT_LABEL[f]}</SelectItem>)}
          </SelectContent>
        </Select>
        {format === "lofi" && (
          <Select value={mood} onValueChange={(v) => set("mood", v)}>
            <SelectTrigger className="sm:w-44"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All moods</SelectItem>
              {MOODS.map((m) => <SelectItem key={m.id} value={m.id}>{m.emoji} {m.name}</SelectItem>)}
            </SelectContent>
          </Select>
        )}
        <Select value={sort} onValueChange={(v) => setSort(v as keyof typeof SORTS)}>
          <SelectTrigger className="sm:w-36"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="newest">Newest</SelectItem>
            <SelectItem value="oldest">Oldest</SelectItem>
            <SelectItem value="longest">Longest</SelectItem>
            <SelectItem value="largest">Largest file</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {list.error && <p className="mb-4 text-sm text-destructive">{list.error}</p>}
      {list.data && items.length === 0 && (
        <Card className="items-center p-10 text-center text-sm text-muted-foreground">
          {inBin
            ? "The recycle bin is empty."
            : list.data.length === 0 && status === "all"
              ? "No finished videos yet. Finish a project to see its videos here."
              : "Nothing matches these filters."}
        </Card>
      )}

      <div className="space-y-8">
        {groups.map(([pid, vids]) => {
          const proj = projectOf(pid)
          const fmt = formatOf(vids[0])
          const N = nicheById(fmt)
          const longs = vids.filter((c) => !isShort(c))
          const shorts = vids.filter(isShort)
          // shorts in folders by language (from the file name: short-i03-id.mp4), easier to check one language at a time
          const byLang = new Map<string, Content[]>()
          for (const c of shorts) byLang.set(langOf(c), [...(byLang.get(langOf(c)) ?? []), c])
          const langGroups = [...byLang.entries()].sort(([a], [b]) => LANG_ORDER.indexOf(a) - LANG_ORDER.indexOf(b))
          return (
            <section key={pid} className="space-y-3">
              <div className="flex flex-wrap items-center gap-2 border-b pb-2">
                <span className={cn("flex size-6 items-center justify-center rounded-md bg-gradient-to-br text-white", N.gradient)}><N.icon className="size-3.5" /></span>
                <span className="font-medium">{proj?.title ?? longs[0]?.title ?? vids[0].title}</span>
                <span className="text-xs text-muted-foreground">
                  {FORMAT_LABEL[fmt]} · {[longs.length ? `${longs.length} long` : "", shorts.length ? `${shorts.length} short${shorts.length === 1 ? "" : "s"}` : ""].filter(Boolean).join(" · ")}
                </span>
                {proj && fmt !== "lofi" && (
                  <Button size="sm" variant="ghost" className="ml-auto" asChild><Link to={proj.href}>Open project <ArrowRight /></Link></Button>
                )}
              </div>
              {longs.length > 0 && (
                <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
                  {longs.map((c) => renderCard(c, false))}
                </div>
              )}
              {shorts.length > 0 && langGroups.length < 2 && (
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6 2xl:grid-cols-8">
                  {shorts.map((c) => renderCard(c, true))}
                </div>
              )}
              {langGroups.length >= 2 && langGroups.map(([lg, list]) => (
                <div key={lg} className="space-y-2 rounded-xl border bg-muted/20 p-3">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <FolderOpen className="size-4 text-muted-foreground" /> shorts-{lg || "other"}
                    <span className="text-xs font-normal text-muted-foreground">{LANG_LABEL[lg] ?? "Other"} · {list.length} short{list.length === 1 ? "" : "s"}</span>
                  </div>
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6 2xl:grid-cols-8">
                    {list.map((c) => renderCard(c, true))}
                  </div>
                </div>
              ))}
            </section>
          )
        })}
      </div>

      <ContentDetail
        item={open}
        channels={channels.data ?? []}
        onClose={closeOpen}
        onChanged={(c) => {
          setLocal((l) => ({ ...l, [c.id]: c }))
          stats.refresh()
        }}
        onDeleted={(id) => {
          set("open", null)
          refreshAll()
          toast("Moved to recycle bin", { action: { label: "Undo", onClick: () => api.restoreContent(id).then(refreshAll) } })
        }}
      />

      <Dialog open={!!confirm} onOpenChange={(o) => !o && setConfirm(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{confirm?.kind === "all" ? `Empty the recycle bin (${list.data?.length ?? 0} videos)?` : "Delete this video for good?"}</DialogTitle>
            <DialogDescription>
              {confirm?.kind === "one" ? `“${confirm.item.title}” — ${fmtBytes(confirm.item.size_bytes)}. ` : `${fmtBytes((list.data ?? []).reduce((n, c) => n + c.size_bytes, 0))} will be freed. `}
              The video, audio, loop and thumbnail files are deleted from disk. This can't be undone. Songs in the track library and
              anything already uploaded to YouTube are not touched.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirm(null)}>Cancel</Button>
            <Button variant="destructive" onClick={purge}><Trash2 /> Delete forever</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
