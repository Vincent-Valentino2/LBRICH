import { useMemo, useState } from "react"
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom"
import {
  ArrowLeft, ArrowRight, CalendarDays, CalendarPlus, ChartLine, Clapperboard, Film, LayoutGrid, Loader2, Settings2, Smartphone, Tv, UsersRound, WandSparkles,
} from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import {
  accountsOn, BRAND_PLATFORMS, BrandAvatar, BrandSettings, PlatformDot, PlatformPanel,
} from "@/components/channels/brand-dialog"
import { ChannelDialog, PLATFORM_LABEL } from "@/components/channels/channel-dialog"
import { brandFormats, GoalMeter, NextPost, ProblemLines, whenLabel } from "@/components/channels/brand-status"
import { PUBLISH_STYLE } from "@/components/content/publish-state"
import { ProjectCard } from "@/components/projects/project-bits"
import { CONTENT_STATUS, fmtLength } from "@/components/content/content-meta"
import { ContentDetail } from "@/components/content/content-detail"
import { ChannelAnalytics } from "@/pages/analytics-channel"
import { api, useApi, type Channel, type Content, type PlatformId } from "@/lib/api"
import { createHref, nicheById } from "@/lib/presets"
import { cn } from "@/lib/utils"

type Tab = "overview" | "videos" | "projects" | "accounts" | "analytics" | "settings"
const TABS: { id: Tab; label: string; icon: typeof LayoutGrid }[] = [
  { id: "overview", label: "Overview", icon: LayoutGrid },
  { id: "videos", label: "Videos", icon: Film },
  { id: "projects", label: "Projects", icon: Clapperboard },
  { id: "accounts", label: "Accounts", icon: UsersRound },
  { id: "analytics", label: "Analytics", icon: ChartLine },
  { id: "settings", label: "Settings", icon: Settings2 },
]

/** One brand: what's next, its videos and projects, its accounts, analytics and settings. */
export function BrandPage() {
  const { id = "" } = useParams()
  const nav = useNavigate()
  const [params, setParams] = useSearchParams()
  const brands = useApi(() => api.brands(), [])
  const summary = useApi(() => api.brandsSummary(), [])
  const platforms = useApi(() => api.platforms(), [])
  const [editing, setEditing] = useState<Channel | null>(null)

  const tab = (TABS.some((t) => t.id === params.get("tab")) ? params.get("tab") : "overview") as Tab
  const platform = (BRAND_PLATFORMS.includes(params.get("platform") as PlatformId) ? params.get("platform") : "youtube") as PlatformId
  const go = (t: Tab, extra: Record<string, string> = {}) => setParams({ ...(t === "overview" ? {} : { tab: t }), ...extra }, { replace: true })
  /** Change one query param and keep the rest (tab, filters). */
  const setParam = (key: string, value: string | null) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    setParams(next, { replace: true })
  }

  const brand = brands.data?.find((b) => b.id === id)
  const s = summary.data?.[id]
  const refresh = () => { brands.refresh(); summary.refresh() }

  if (brands.error) return <p className="text-sm text-destructive">{brands.error}</p>
  if (!brands.data) return <Loader2 className="animate-spin text-muted-foreground" />
  if (!brand) return <p className="text-sm text-muted-foreground">No such brand. <Link to="/channels" className="underline">Back to Brands</Link></p>

  const formats = brandFormats(brand)
  const subs = brand.channels.reduce((n, c) => n + Number(c.stats?.subscribers ?? 0), 0)

  return (
    <>
      <div className="mb-5 overflow-hidden rounded-xl border bg-card">
        <div className="relative h-16" style={{ background: `linear-gradient(120deg, ${brand.color}, ${brand.color}55)` }}>
          <Button variant="secondary" size="sm" className="absolute left-3 top-3 h-7 bg-background/80 backdrop-blur" asChild>
            <Link to="/channels"><ArrowLeft /> Brands</Link>
          </Button>
        </div>
        <div className="flex flex-wrap items-end gap-4 px-5 pb-4">
          <div className="-mt-8 rounded-full bg-background p-1"><BrandAvatar brand={brand} size={64} /></div>
          <div className="min-w-0 flex-1 pt-2">
            <h1 className="truncate text-2xl font-semibold tracking-tight">{brand.name}</h1>
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-muted-foreground">
              {formats.map((f) => { const N = nicheById(f); return <span key={f} className="inline-flex items-center gap-1"><N.icon className="size-3.5" /> {N.name}</span> })}
              {formats.length > 0 && <span aria-hidden>·</span>}
              <span>{subs.toLocaleString()} subscriber{subs === 1 ? "" : "s"}</span>
              <span aria-hidden>·</span>
              <span>{brand.channels.length} account{brand.channels.length === 1 ? "" : "s"}</span>
            </div>
          </div>
          <div className="flex gap-2">
            <Button variant="outline" asChild><Link to="/planner"><CalendarPlus /> Planner</Link></Button>
            <Button asChild><Link to={formats.length === 1 ? createHref(nicheById(formats[0])) : "/create"}><WandSparkles /> New video</Link></Button>
          </div>
        </div>
        <nav className="flex gap-1 overflow-x-auto border-t px-3">
          {TABS.map((t) => (
            <button key={t.id} type="button" onClick={() => go(t.id)}
              className={cn("flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-sm transition-colors",
                tab === t.id ? "border-primary font-medium text-foreground" : "border-transparent text-muted-foreground hover:text-foreground")}>
              <t.icon className="size-4" /> {t.label}
              {t.id === "accounts" && s && s.problems.length > 0 && <span className="size-1.5 rounded-full bg-amber-500" />}
            </button>
          ))}
        </nav>
      </div>

      {tab === "overview" && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {[
              ["Ready to post", s?.ready, () => go("videos", { status: "ready" })],
              ["Scheduled this week", s?.scheduled_week, () => nav("/planner")],
              ["Posted in 30 days", s?.published_30d, () => go("videos", { status: "published" })],
              ["Being made", s?.in_progress_total, () => go("projects")],
            ].map(([label, value, onClick]) => (
              <button key={label as string} type="button" onClick={onClick as () => void} className="text-left">
                <Card className="gap-1 py-4 transition-colors hover:bg-accent/40">
                  <CardContent className="px-4">
                    <div className="text-xs text-muted-foreground">{label as string}</div>
                    <div className="mt-1 text-2xl font-semibold tabular-nums">{(value as number | undefined) ?? "—"}</div>
                  </CardContent>
                </Card>
              </button>
            ))}
          </div>
          {s && (s.problems.length > 0 || s.stuck > 0) && (
            <Card className="gap-2 border-amber-500/40 bg-amber-500/5 py-4">
              <CardContent className="px-4"><ProblemLines brand={brand} s={s} limit={10} /></CardContent>
            </Card>
          )}
          <div className="grid gap-4 lg:grid-cols-[3fr_2fr]">
            <Card className="gap-3">
              <CardHeader><CardTitle className="text-base">Next two weeks</CardTitle></CardHeader>
              <CardContent><Upcoming brandId={brand.id} /></CardContent>
            </Card>
            <div className="space-y-4">
              <Card className="gap-3">
                <CardHeader><CardTitle className="text-base">Next post</CardTitle></CardHeader>
                <CardContent>{s ? <NextPost s={s} brandId={brand.id} /> : <Loader2 className="animate-spin" />}</CardContent>
              </Card>
              <Card className="gap-3">
                <CardHeader>
                  <CardTitle className="flex items-center justify-between text-base">
                    Weekly goal
                    <Button size="sm" variant="ghost" className="h-7" onClick={() => go("settings")}>Change</Button>
                  </CardTitle>
                </CardHeader>
                <CardContent>{s && <GoalMeter s={s} />}</CardContent>
              </Card>
            </div>
          </div>
        </div>
      )}

      {tab === "videos" && (
        <BrandVideos brandId={brand.id} channels={brand.channels} status={params.get("status")} onStatus={(st) => setParam("status", st)}
          openId={params.get("open")} onOpen={(id) => setParam("open", id)} onChanged={summary.refresh} />
      )}
      {tab === "projects" && <BrandProjects channelIds={brand.channels.map((c) => c.id)} formats={formats} channels={brand.channels} />}

      {tab === "accounts" && (
        <div className="grid gap-5 lg:grid-cols-[200px_1fr]">
          <nav className="flex gap-1 lg:flex-col">
            {BRAND_PLATFORMS.map((p) => (
              <button key={p} type="button" onClick={() => go("accounts", { platform: p })}
                className={cn("flex items-center gap-2 rounded-md px-3 py-2 text-left text-sm transition-colors hover:bg-accent", platform === p && "bg-accent font-medium")}>
                <PlatformDot brand={brand} platform={p} platforms={platforms.data ?? undefined} /> {PLATFORM_LABEL[p]}
                <span className="ml-auto text-xs text-muted-foreground">{accountsOn(brand, p).length || ""}</span>
              </button>
            ))}
          </nav>
          <div className="min-w-0">
            <PlatformPanel key={platform} brand={brand} platform={platform} info={platforms.data?.[platform]} onEdit={setEditing} onChanged={refresh} />
          </div>
        </div>
      )}

      {tab === "analytics" && <BrandAnalytics channels={brand.channels} />}
      {tab === "settings" && (
        <div className="max-w-2xl">
          <BrandSettings key={brand.id + JSON.stringify([brand.formats, brand.goal])} brand={brand} onChanged={refresh} onDeleted={() => nav("/channels")} />
        </div>
      )}

      <ChannelDialog open={!!editing} channel={editing} onClose={() => setEditing(null)}
        onSaved={(c) => { setEditing(null); refresh(); toast.success(`Saved ${c.name}`) }} />
    </>
  )
}

/** Scheduled and published posts over the next 14 days, one row per day that has any. */
function Upcoming({ brandId }: { brandId: string }) {
  const list = useApi(() => api.content({ brand: brandId }), [brandId])
  const days = useMemo(() => {
    const out: { key: string; date: Date; items: Content[] }[] = []
    const start = new Date(); start.setHours(0, 0, 0, 0)
    for (let i = 0; i < 14; i++) {
      const d = new Date(start); d.setDate(start.getDate() + i)
      const next = new Date(d); next.setDate(d.getDate() + 1)
      const items = (list.data ?? []).filter((c) => {
        const t = c.status === "published" ? c.published_at : c.status === "scheduled" ? c.scheduled_at : null
        return t && new Date(t) >= d && new Date(t) < next
      })
      out.push({ key: d.toDateString(), date: d, items })
    }
    return out
  }, [list.data])
  if (!list.data) return <Loader2 className="animate-spin text-muted-foreground" />
  return (
    <div className="grid grid-cols-7 gap-1.5">
      {days.map(({ key, date, items }) => (
        <Link key={key} to="/planner"
          className={cn("min-h-20 rounded-md border p-1.5 text-[11px] transition-colors hover:bg-accent/50", items.length === 0 && "border-dashed bg-muted/20")}>
          <div className="mb-1 flex justify-between text-muted-foreground">
            <span>{date.toLocaleDateString(undefined, { weekday: "short" })}</span><span>{date.getDate()}</span>
          </div>
          {items.map((c) => {
            const P = PUBLISH_STYLE[c.publish?.state ?? "none"]
            return (
              <div key={c.id} title={`${c.title}\n${c.publish?.label ?? ""}`} className="mb-0.5 flex items-center gap-1 truncate">
                <span className={cn("size-1.5 shrink-0 rounded-full", P.dot)} />
                {c.kind.endsWith("_short") ? <Smartphone className="size-3 shrink-0" /> : <Tv className="size-3 shrink-0" />}
                <span className="truncate">{c.title}</span>
              </div>
            )
          })}
        </Link>
      ))}
    </div>
  )
}

/** This brand's finished videos. Opening one shows its details right here, without leaving the brand. */
function BrandVideos({ brandId, channels, status, onStatus, openId, onOpen, onChanged }: {
  brandId: string; channels: Channel[]; status: string | null; onStatus: (s: string | null) => void
  openId: string | null; onOpen: (id: string | null) => void; onChanged: () => void
}) {
  const list = useApi(() => api.content({ brand: brandId, status: status ?? undefined }), [brandId, status])
  const opened = useApi(() => (openId ? api.contentItem(openId) : Promise.resolve(null)), [openId])
  const [length, setLength] = useState<"all" | "long" | "short">("all")
  const items = (list.data ?? []).filter((c) => length === "all" || (length === "short") === c.kind.endsWith("_short"))
  const open = (openId && (list.data?.find((c) => c.id === openId) ?? opened.data)) || null
  return (
    <div className="space-y-4">
      <div className="inline-flex rounded-lg border bg-muted p-1">
        {([["all", "All videos", Film], ["long", "Long videos", Tv], ["short", "Shorts", Smartphone]] as const).map(([k, label, Icon]) => (
          <button key={k} type="button" onClick={() => setLength(k)}
            className={cn("flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm transition-colors", length === k ? "bg-background font-medium shadow-sm" : "text-muted-foreground hover:text-foreground")}>
            <Icon className="size-4" /> {label}
          </button>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        {([null, "ready", "scheduled", "published"] as const).map((st) => (
          <button key={st ?? "all"} type="button" onClick={() => onStatus(st)}
            className={cn("rounded-full border px-3 py-1 text-sm transition-colors", status === st ? "border-primary bg-primary text-primary-foreground" : "hover:bg-accent")}>
            {st ? CONTENT_STATUS[st].label : "All"}
          </button>
        ))}
        <Button variant="ghost" size="sm" className="ml-auto" asChild><Link to={`/content?brand=${brandId}`}>All finished videos <ArrowRight /></Link></Button>
      </div>
      {!list.data && <Loader2 className="animate-spin text-muted-foreground" />}
      {list.data && items.length === 0 && <Card className="p-8 text-center text-sm text-muted-foreground">No videos here.</Card>}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6 2xl:grid-cols-8">
        {items.map((c) => {
          const short = c.kind.endsWith("_short")
          const P = PUBLISH_STYLE[c.publish?.state ?? "none"]
          return (
            <button key={c.id} type="button" onClick={() => onOpen(c.id)} className={cn("group space-y-1 text-left", !short && "col-span-2")}>
              <div className={cn("relative overflow-hidden rounded-md border bg-muted", short ? "aspect-[9/16]" : "aspect-video")}>
                {c.thumbnail_url && <img src={c.thumbnail_url} alt="" loading="lazy" className="size-full object-cover transition-transform group-hover:scale-[1.02]" />}
                <span className="absolute bottom-1.5 right-1.5 rounded bg-black/70 px-1 text-[11px] text-white">{fmtLength(c.duration_sec)}</span>
              </div>
              <div className="line-clamp-2 text-xs font-medium">{c.title}</div>
              <div className="flex items-center gap-1 text-[11px] text-muted-foreground">
                {c.status === "scheduled" && c.scheduled_at ? <><span className={cn("size-1.5 rounded-full", P.dot)} />{whenLabel(c.scheduled_at)}</> : CONTENT_STATUS[c.status].label}
              </div>
            </button>
          )
        })}
      </div>
      <ContentDetail
        item={open}
        channels={channels}
        onClose={() => onOpen(null)}
        onChanged={() => { list.refresh(); onChanged() }}
        onDeleted={(id) => {
          onOpen(null)
          list.refresh()
          onChanged()
          toast("Moved to recycle bin", { action: { label: "Undo", onClick: () => api.restoreContent(id).then(() => { list.refresh(); onChanged() }) } })
        }}
      />
    </div>
  )
}

function BrandProjects({ channelIds, formats, channels }: { channelIds: string[]; formats: string[]; channels: Channel[] }) {
  const list = useApi(() => api.overviewProjects(), [])
  const items = (list.data ?? []).filter((p) => p.channel_id && channelIds.includes(p.channel_id))
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {formats.map((f) => { const N = nicheById(f); return <Button key={f} variant="outline" size="sm" asChild><Link to={createHref(N)}><N.icon /> New {N.name.toLowerCase()}</Link></Button> })}
      </div>
      {list.data && items.length === 0 && (
        <Card className="p-8 text-center text-sm text-muted-foreground">
          No projects for this brand yet. Pick this brand's channel when you start one, or set it on an existing project.
        </Card>
      )}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {items.map((p) => <ProjectCard key={`${p.format}-${p.id}`} p={p} channel={channels.find((c) => c.id === p.channel_id)} onChanged={list.refresh} />)}
      </div>
    </div>
  )
}

function BrandAnalytics({ channels }: { channels: Channel[] }) {
  const withStats = channels.filter((c) => c.connected)
  const [pick, setPick] = useState(withStats[0]?.id)
  if (!withStats.length) {
    return (
      <Card className="items-center gap-2 p-10 text-center text-sm text-muted-foreground">
        <CalendarDays className="size-6" /> Sign in an account under Accounts to see its subscribers, views and top videos here.
      </Card>
    )
  }
  return (
    <div className="space-y-4">
      {withStats.length > 1 && (
        <div className="flex flex-wrap gap-1.5">
          {withStats.map((c) => (
            <Button key={c.id} size="sm" variant={pick === c.id ? "default" : "outline"} onClick={() => setPick(c.id)}>
              {PLATFORM_LABEL[c.platform]} · {c.external_title ?? c.name}
            </Button>
          ))}
        </div>
      )}
      {pick && <ChannelAnalytics key={pick} id={pick} embedded />}
    </div>
  )
}
