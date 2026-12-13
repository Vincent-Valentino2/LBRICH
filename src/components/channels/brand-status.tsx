import { Link } from "react-router-dom"
import { AlertTriangle, ArrowRight, CalendarDays, CalendarPlus, Smartphone, Tv, WandSparkles } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { BRAND_PLATFORMS, BrandAvatar, PlatformStatus } from "@/components/channels/brand-dialog"
import { PUBLISH_STYLE } from "@/components/content/publish-state"
import { stageMeta } from "@/components/projects/project-bits"
import type { Brand, BrandSummary, PlatformId, PlatformInfo } from "@/lib/api"
import { createHref, nicheById } from "@/lib/presets"
import { cn } from "@/lib/utils"

export const brandFormats = (b: Brand) => (b.formats?.length ? b.formats : [b.niche_id])

/** "Thu 14 Dec, 18:00" */
export const whenLabel = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })

/** This week's posts against the brand's goal. */
export function GoalMeter({ s, compact }: { s: BrandSummary; compact?: boolean }) {
  const rows = ([["long", "Long", Tv], ["short", "Shorts", Smartphone]] as const).filter(([k]) => s.goal[k])
  if (!rows.length) return compact ? null : <p className="text-xs text-muted-foreground">No weekly goal. Set one in Settings.</p>
  return (
    <div className={cn("grid gap-2", !compact && rows.length > 1 && "sm:grid-cols-2")}>
      {rows.map(([k, label, Icon]) => {
        const have = s.week[k]
        const want = s.goal[k] ?? 0
        return (
          <div key={k} className="space-y-1">
            <div className="flex items-center justify-between text-xs">
              <span className="inline-flex items-center gap-1 text-muted-foreground"><Icon className="size-3" /> {label} this week</span>
              <span className={cn("tabular-nums font-medium", have >= want ? "text-emerald-600" : "text-foreground")}>{have}/{want}</span>
            </div>
            <Progress value={Math.min(100, (100 * have) / Math.max(1, want))} />
          </div>
        )
      })}
    </div>
  )
}

/** The next scheduled post, or a nudge to plan one. Opens on the brand's own Videos tab. */
export function NextPost({ s, brandId }: { s: BrandSummary; brandId: string }) {
  if (!s.next) {
    return (
      <div className="flex items-center gap-3 rounded-lg border border-dashed p-2.5 text-sm text-muted-foreground">
        <CalendarDays className="size-4 shrink-0" />
        <span className="flex-1">Nothing scheduled{s.ready ? ` · ${s.ready} ready to post` : ""}</span>
        {s.ready > 0 && <Button size="sm" variant="outline" className="h-7" asChild><Link to="/planner"><CalendarPlus /> Plan</Link></Button>}
      </div>
    )
  }
  const P = PUBLISH_STYLE[s.next.publish.state]
  return (
    <Link to={`/brands/${brandId}?tab=videos&open=${s.next.id}`} className="flex items-center gap-3 rounded-lg border p-2 hover:bg-accent">
      <div className={cn("shrink-0 overflow-hidden rounded bg-muted", s.next.short ? "aspect-[9/16] w-8" : "aspect-video w-16")}>
        {s.next.thumbnail_url && <img src={s.next.thumbnail_url} alt="" className="size-full object-cover" />}
      </div>
      <div className="min-w-0 flex-1">
        <div className="text-[11px] uppercase tracking-wide text-muted-foreground">Next post · {whenLabel(s.next.when)}</div>
        <div className="truncate text-sm font-medium">{s.next.title}</div>
        <div className={cn("flex items-center gap-1 text-[11px]", P.className)}><P.icon className="size-3" /> {s.next.publish.label}</div>
      </div>
    </Link>
  )
}

/** Account problems in plain words, each with where to fix it. */
export function ProblemLines({ brand, s, limit = 3 }: { brand: Brand; s: BrandSummary; limit?: number }) {
  if (!s.problems.length && !s.stuck) return null
  return (
    <div className="space-y-1">
      {s.stuck > 0 && (
        <Link to="/planner" className="flex items-start gap-1.5 text-xs text-destructive hover:underline">
          <AlertTriangle className="mt-px size-3.5 shrink-0" /> {s.stuck} scheduled video{s.stuck === 1 ? "" : "s"} can't go out on {s.stuck === 1 ? "its" : "their"} own
        </Link>
      )}
      {s.problems.slice(0, limit).map((p) => (
        <Link key={`${p.channel_id}-${p.kind}`} to={`/brands/${brand.id}?tab=accounts&platform=${p.platform === "youtube_shorts" ? "youtube" : p.platform}`}
          className="flex items-start gap-1.5 text-xs text-amber-700 hover:underline dark:text-amber-300">
          <AlertTriangle className="mt-px size-3.5 shrink-0" />
          <span className="flex-1">{p.message}</span>
          <span className="shrink-0 font-medium">{p.fix} →</span>
        </Link>
      ))}
    </div>
  )
}

/** A brand at a glance: numbers, next post, what's being made, what's broken. */
export function BrandCard({ brand, s, platforms }: { brand: Brand; s?: BrandSummary; platforms?: Record<PlatformId, PlatformInfo> }) {
  const formats = brandFormats(brand)
  const href = `/brands/${brand.id}`
  return (
    <Card className="gap-0 overflow-hidden py-0">
      <div className="h-1.5" style={{ background: brand.color }} />
      <div className="flex items-center gap-3 p-4 pb-3">
        <BrandAvatar brand={brand} />
        <div className="min-w-0 flex-1">
          <Link to={href} className="block truncate font-semibold hover:underline">{brand.name}</Link>
          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            {formats.map((f) => {
              const N = nicheById(f)
              return (
                <Tooltip key={f}>
                  <TooltipTrigger asChild><span className="inline-flex items-center gap-1"><N.icon className="size-3.5" />{formats.length === 1 && N.name}</span></TooltipTrigger>
                  <TooltipContent>{N.name}</TooltipContent>
                </Tooltip>
              )
            })}
          </div>
        </div>
        <div className="flex gap-1">
          {BRAND_PLATFORMS.map((p) => (
            <Link key={p} to={`${href}?tab=accounts&platform=${p}`} aria-label={`${brand.name} on ${p}`}>
              <PlatformStatus brand={brand} platform={p} platforms={platforms} iconOnly />
            </Link>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-3 divide-x border-y text-center">
        {[
          ["Ready", s?.ready, `${href}?tab=videos&status=ready`],
          ["This week", s?.scheduled_week, "/planner"],
          ["Posted 30d", s?.published_30d, `${href}?tab=videos&status=published`],
        ].map(([label, value, to]) => (
          <Link key={label as string} to={to as string} className="py-2.5 hover:bg-accent/50">
            <div className="text-lg font-semibold tabular-nums">{value ?? "—"}</div>
            <div className="text-[11px] text-muted-foreground">{label}</div>
          </Link>
        ))}
      </div>

      <div className="flex flex-1 flex-col gap-3 p-4">
        {s && <NextPost s={s} brandId={brand.id} />}
        {s && <GoalMeter s={s} compact />}
        {s && s.in_progress.length > 0 && (
          <div className="space-y-1">
            <div className="text-[11px] uppercase tracking-wide text-muted-foreground">Making · {s.in_progress_total}</div>
            {s.in_progress.slice(0, 2).map((p) => (
              <Link key={p.id} to={p.href} className="flex items-center gap-2 text-sm hover:underline">
                <span className={cn("shrink-0 rounded px-1.5 py-0.5 text-[10px]", stageMeta(p.stage).className)}>{stageMeta(p.stage).label}</span>
                <span className="truncate">{p.title}</span>
              </Link>
            ))}
          </div>
        )}
        {s && <ProblemLines brand={brand} s={s} limit={2} />}
        <div className="mt-auto flex gap-2 pt-1">
          <Button size="sm" asChild><Link to={href}>Open <ArrowRight /></Link></Button>
          <Button size="sm" variant="outline" asChild><Link to={formats.length === 1 ? createHref(nicheById(formats[0])) : "/create"}><WandSparkles /> New video</Link></Button>
        </div>
      </div>
    </Card>
  )
}
