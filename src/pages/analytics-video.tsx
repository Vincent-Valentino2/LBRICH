import { useMemo, useState } from "react"
import { Link, useParams } from "react-router-dom"
import { ArrowLeft, Clock, Eye, Heart, MessageCircle, Percent, Share2, Timer } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { TrendChart } from "@/components/charts/trend-chart"
import { EXACT_NOTE, KpiTile, compact, fmtDuration, fmtHours } from "@/components/analytics/kpi"
import { OpenLink, RangePicker } from "@/components/analytics/shared"
import { PLATFORM_LABEL } from "@/components/channels/channel-dialog"
import { api, useApi } from "@/lib/api"

export function VideoAnalyticsPage() {
  const { id = "" } = useParams()
  const [days, setDays] = useState(28)
  const data = useApi(() => api.analyticsVideo(id, days), [id, days])
  const d = data.data
  const [allChecks, setAllChecks] = useState(false)
  // Each sync stores a snapshot; only the ones where a number moved are worth reading.
  const changes = useMemo(() => {
    const h = d?.history ?? []
    return h
      .map((row, i) => ({ row, prev: h[i + 1] }))
      .filter(({ row, prev }) => !prev || row.views !== prev.views || row.likes !== prev.likes || row.comments !== prev.comments)
  }, [d?.history])

  return (
    <>
      <div className="mb-5 flex flex-wrap items-start gap-4">
        <Button variant="ghost" size="icon" asChild aria-label="Back">
          <Link to={d?.channel ? `/analytics/channels/${d.channel.id}` : "/analytics"}><ArrowLeft /></Link>
        </Button>
        {d?.thumbnail_url && <img src={d.thumbnail_url} alt="" referrerPolicy="no-referrer" className="aspect-video w-32 rounded-lg object-cover sm:w-44" />}
        <div className="min-w-0 flex-1 basis-full space-y-1 sm:basis-0">
          <h1 className="line-clamp-2 text-xl font-semibold tracking-tight">{d?.title ?? "Video"}</h1>
          {d && (
            <p className="text-sm text-muted-foreground">
              {d.channel && <><span className="mr-1.5 inline-block size-2 rounded-full align-middle" style={{ background: d.channel.color }} />{d.channel.name} · {PLATFORM_LABEL[d.channel.platform]} ·</>}
              {d.published_at ? ` published ${new Date(d.published_at).toLocaleDateString(undefined, { dateStyle: "medium" })}` : " not published"}
              {d.duration_sec ? ` · ${fmtDuration(d.duration_sec)}` : ""}
            </p>
          )}
          <div className="flex flex-wrap gap-2 pt-1">
            {d?.url && <OpenLink href={d.url}>Watch</OpenLink>}
            {d?.platform.startsWith("youtube") && d.url && <OpenLink href={`https://studio.youtube.com/video/${d.url.split("/").pop()}/analytics`}>YouTube Studio</OpenLink>}
            {d?.content_id && <Button variant="outline" size="sm" asChild><Link to={`/content?open=${d.content_id}`}>Open in Content</Link></Button>}
          </div>
        </div>
      </div>

      {data.error && <p className="text-sm text-destructive">{data.error}</p>}
      {d && (() => {
        const na = d.platform.startsWith("youtube") ? "Needs YouTube Analytics" : `Not tracked for ${PLATFORM_LABEL[d.platform]}`
        return (
        <div className="space-y-5">
          <RangePicker value={days} onChange={setDays} />
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <KpiTile label={`Views (${days === 365 ? "1 year" : `${days} days`})`} icon={Eye} value={compact.format(d.kpis.views.value)} change={d.kpis.views.change} />
            <KpiTile label="Lifetime views" icon={Eye} value={compact.format(d.lifetime.views)} hint="all time" />
            <KpiTile label="Watch time (hours)" icon={Clock} value={d.exact ? fmtHours(d.kpis.watch_minutes.value) : "—"} change={d.kpis.watch_minutes.change} hint={d.exact ? undefined : na} muted={!d.exact} />
            <KpiTile label="Avg. view duration" icon={Timer} value={d.avg_view_sec ? fmtDuration(d.avg_view_sec) : "—"} hint={d.avg_view_sec ? "per view in this period" : na} muted={!d.avg_view_sec} />
            <KpiTile label="Avg. % watched" icon={Percent} value={d.avg_view_pct ? `${Math.round(d.avg_view_pct * 100)}%` : "—"} hint={d.avg_view_pct ? "of the video's length" : na} muted={!d.avg_view_pct} />
            <KpiTile label="Likes" icon={Heart} value={compact.format(d.lifetime.likes)} hint="all time" />
            <KpiTile label="Comments" icon={MessageCircle} value={compact.format(d.lifetime.comments)} hint="all time" />
            <KpiTile label="Shares" icon={Share2} value={d.lifetime.shares ? compact.format(d.lifetime.shares) : "—"} hint={d.lifetime.shares ? "all time" : "not reported"} />
          </div>

          <div className="grid gap-5 xl:grid-cols-2">
            <Card><CardContent className="px-4">
              <TrendChart label="Views" data={d.series.map((r) => ({ day: r.day, value: r.views }))} note={d.exact ? EXACT_NOTE : "Estimated from the change between syncs / entries."} />
            </CardContent></Card>
            <Card><CardContent className="px-4">
              {d.exact ? (
                <TrendChart label="Watch hours" data={d.series.map((r) => ({ day: r.day, value: r.watch_minutes / 60 }))} format={(v) => (v >= 10 ? compact.format(v) : v.toFixed(1))} />
              ) : (
                <TrendChart label="Likes" data={d.series.map((r) => ({ day: r.day, value: r.likes }))} />
              )}
            </CardContent></Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Recorded totals</CardTitle>
              <CardDescription>
                Lifetime totals each time LBRich checked
                {!allChecks && d.history.length > changes.length ? ` — showing the ${changes.length} checks where a number changed` : ""}.
              </CardDescription>
              {d.history.length > changes.length && (
                <CardAction>
                  <Button variant="ghost" size="sm" onClick={() => setAllChecks((v) => !v)}>
                    {allChecks ? "Only changes" : `All ${d.history.length} checks`}
                  </Button>
                </CardAction>
              )}
            </CardHeader>
            <CardContent className="overflow-x-auto">
              {d.history.length === 0 ? (
                <p className="py-4 text-center text-sm text-muted-foreground">Nothing recorded yet. Sync now to take the first reading.</p>
              ) : (
                <table className="w-full text-sm">
                  <thead className="text-xs text-muted-foreground">
                    <tr className="border-b">
                      <th className="py-2 pr-3 text-left font-medium">When</th>
                      <th className="w-28 px-3 py-2 text-right font-medium">Views</th>
                      <th className="w-28 px-3 py-2 text-right font-medium">Likes</th>
                      <th className="w-28 px-3 py-2 text-right font-medium">Comments</th>
                      <th className="w-36 py-2 pl-6 text-left font-medium">Source</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(allChecks ? d.history.map((row, i) => ({ row, prev: d.history[i + 1] })) : changes).map(({ row: h, prev }, i) => (
                      <tr key={`${h.at}-${i}`} className="border-b last:border-0">
                        <td className="py-2 pr-3 whitespace-nowrap">{new Date(h.at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}</td>
                        <Total value={h.views} prev={prev?.views} />
                        <Total value={h.likes} prev={prev?.likes} />
                        <Total value={h.comments} prev={prev?.comments} />
                        <td className="py-2 pl-6 text-xs whitespace-nowrap text-muted-foreground">{h.source === "manual" ? "Entered by you" : "YouTube API"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>
        </div>
        )
      })()}
    </>
  )
}

/** A lifetime total, with how much it grew since the reading before. */
function Total({ value, prev }: { value: number | null | undefined; prev: number | null | undefined }) {
  const delta = value != null && prev != null ? value - prev : 0
  return (
    <td className="px-3 py-2 text-right tabular-nums">
      {value != null ? value.toLocaleString() : "—"}
      {delta !== 0 && (
        <span className={delta > 0 ? "ml-1.5 text-xs text-emerald-600 dark:text-emerald-400" : "ml-1.5 text-xs text-red-600 dark:text-red-400"}>
          {delta > 0 ? "+" : ""}{delta.toLocaleString()}
        </span>
      )}
    </td>
  )
}
