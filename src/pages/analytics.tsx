import { useState } from "react"
import { Link } from "react-router-dom"
import { AlertTriangle, CalendarPlus, Clock, Eye, Heart, PencilLine, Users } from "lucide-react"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { PageHeader } from "@/components/layout/app-layout"
import { TrendChart, Sparkline } from "@/components/charts/trend-chart"
import { Change, EXACT_NOTE, KpiTile, compact, fmtHours } from "@/components/analytics/kpi"
import { ChannelAvatar, RangePicker, SyncButton, VideosTable } from "@/components/analytics/shared"
import { ManualStatsDialog } from "@/components/analytics/manual-stats-dialog"
import { PLATFORM_LABEL } from "@/components/channels/channel-dialog"
import { api, useApi, type PlatformId } from "@/lib/api"

export function AnalyticsPage() {
  const [days, setDays] = useState(28)
  const [platform, setPlatform] = useState<string>("all")
  const [manualOpen, setManualOpen] = useState(false)
  const data = useApi(() => api.analyticsOverview(days, platform === "all" ? undefined : platform), [days, platform])
  const d = data.data
  const anyExact = d?.channels.some((c) => c.exact)
  const lastSync = d?.channels.map((c) => c.synced_at).filter(Boolean).sort().at(-1)
  const maxPlatformViews = Math.max(1, ...(d?.platforms.map((p) => p.views) ?? [1]))

  return (
    <>
      <PageHeader
        title="Analytics"
        description={`All channels, all platforms${lastSync ? ` · synced ${new Date(lastSync).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}` : ""}`}
        actions={
          <>
            <Button variant="outline" onClick={() => setManualOpen(true)} disabled={!d?.channels.length}><PencilLine /> Add stats</Button>
            <SyncButton onDone={data.refresh} />
          </>
        }
      />

      <div className="mb-5 flex flex-wrap items-center gap-3">
        <RangePicker value={days} onChange={setDays} />
        <Select value={platform} onValueChange={setPlatform}>
          <SelectTrigger className="w-48"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All platforms</SelectItem>
            {(Object.keys(PLATFORM_LABEL) as PlatformId[]).map((p) => <SelectItem key={p} value={p}>{PLATFORM_LABEL[p]}</SelectItem>)}
          </SelectContent>
        </Select>
      </div>

      {data.error && <p className="mb-4 text-sm text-destructive">{data.error}</p>}
      {d && d.channels.length === 0 && (
        <Card className="items-center p-10 text-center text-sm text-muted-foreground">
          No channels yet — <Link to="/channels" className="underline">add your channels</Link> to see analytics.
        </Card>
      )}

      {d && d.channels.length > 0 && (
        <div className="space-y-5">
          {d.estimated && (
            <p className="flex items-start gap-2 rounded-xl border bg-card p-3 text-xs text-muted-foreground">
              <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-amber-500" />
              <span>
                Some daily numbers are estimated from the change between syncs or manual entries. For exact daily views and watch time, reconnect a YouTube
                channel with YouTube Analytics access on its{" "}
                <Link to="/channels" className="font-medium text-foreground underline underline-offset-2">brand page</Link>.
              </span>
            </p>
          )}

          <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            <KpiTile label="Views" icon={Eye} value={compact.format(d.kpis.views.value)} change={d.kpis.views.change} />
            <KpiTile
              label="Watch time (hours)"
              icon={Clock}
              value={anyExact ? fmtHours(d.kpis.watch_minutes.value) : "—"}
              change={d.kpis.watch_minutes.change}
              hint={anyExact ? undefined : "Needs YouTube Analytics"}
              muted={!anyExact}
            />
            <KpiTile label="Likes" icon={Heart} value={compact.format(d.kpis.likes.value)} change={d.kpis.likes.change} />
            <KpiTile
              label="Subscribers"
              icon={Users}
              value={compact.format(d.subscribers)}
              hint={d.kpis.subs_net.value ? `${d.kpis.subs_net.value > 0 ? "+" : ""}${compact.format(d.kpis.subs_net.value)} in this period` : "no change in this period"}
            />
            <KpiTile label="Videos published" icon={CalendarPlus} value={String(d.published)} hint={`in the last ${days} days`} />
          </div>

          <Card>
            <CardContent className="px-4">
              <TrendChart label="Views" data={d.series.map((r) => ({ day: r.day, value: r.views }))} emptyText="No views recorded in this period yet — sync after your first uploads" note={anyExact ? EXACT_NOTE : undefined} />
            </CardContent>
          </Card>

          <div className="grid gap-5 xl:grid-cols-[2fr_1fr]">
            <Card>
              <CardHeader>
                <CardTitle>Channels</CardTitle>
                <CardDescription>Views in the last {days} days, compared with the {days} days before.</CardDescription>
              </CardHeader>
              <CardContent className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="text-xs text-muted-foreground">
                    <tr className="border-b">
                      <th className="py-2 pr-3 text-left font-medium">Channel</th>
                      <th className="px-3 py-2 text-right font-medium">Subscribers</th>
                      <th className="px-3 py-2 text-right font-medium">Views</th>
                      <th className="hidden px-3 py-2 text-left font-medium sm:table-cell">Change</th>
                      <th className="hidden px-3 py-2 text-left font-medium md:table-cell">Trend</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.channels.map((c) => (
                      <tr key={c.id} className="border-b last:border-0 hover:bg-muted/50">
                        <td className="py-2 pr-3">
                          <Link to={`/analytics/channels/${c.id}`} className="flex items-center gap-2.5">
                            <ChannelAvatar c={c} />
                            <span className="min-w-0">
                              <span className="block truncate font-medium">{c.name}</span>
                              <span className="text-xs text-muted-foreground">
                                {PLATFORM_LABEL[c.platform]}
                                {c.manual ? " · manual stats" : !c.connected ? " · not connected" : !c.has_analytics ? " · basic stats" : " · YouTube Analytics"}
                              </span>
                            </span>
                          </Link>
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums">{c.subscribers != null ? compact.format(c.subscribers) : "—"}</td>
                        <td className="px-3 py-2 text-right tabular-nums">{compact.format(c.kpis.views.value)}</td>
                        <td className="hidden px-3 py-2 sm:table-cell"><Change change={c.kpis.views.change} /></td>
                        <td className="hidden px-3 py-2 md:table-cell"><Sparkline values={c.spark} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Platforms</CardTitle>
                <CardDescription>Share of views in this period.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {d.platforms.map((p) => (
                  <div key={p.platform} className="space-y-1">
                    <div className="flex justify-between text-sm">
                      <span>{PLATFORM_LABEL[p.platform]} <span className="text-xs text-muted-foreground">· {p.channels} channel{p.channels > 1 ? "s" : ""}</span></span>
                      <span className="tabular-nums">{compact.format(p.views)}</span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full bg-muted">
                      <div className="h-full rounded-full bg-[var(--chart-1)]" style={{ width: `${(p.views / maxPlatformViews) * 100}%` }} />
                    </div>
                    <div className="text-[11px] text-muted-foreground">{compact.format(p.subscribers)} subscribers / followers</div>
                  </div>
                ))}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Top videos</CardTitle>
              <CardDescription>Most views in the last {days} days, across every channel.</CardDescription>
            </CardHeader>
            <CardContent>
              <VideosTable rows={d.top_videos} channels={d.channels} days={days} empty="No videos yet. Upload from Content, then Sync now — videos already on your channels show up too." />
            </CardContent>
          </Card>
        </div>
      )}

      <ManualStatsDialog open={manualOpen} channels={d?.channels ?? []} onClose={() => setManualOpen(false)} onSaved={data.refresh} />
    </>
  )
}
