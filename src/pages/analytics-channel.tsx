import { useState } from "react"
import { Link, useParams } from "react-router-dom"
import { AlertTriangle, ArrowLeft, Clock, Eye, Heart, Link2, MessageCircle, PencilLine, Users } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { TrendChart } from "@/components/charts/trend-chart"
import { EXACT_NOTE, KpiTile, compact, fmtHours } from "@/components/analytics/kpi"
import { ChannelAvatar, RangePicker, SyncButton, VideosTable } from "@/components/analytics/shared"
import { ManualStatsDialog } from "@/components/analytics/manual-stats-dialog"
import { PLATFORM_LABEL } from "@/components/channels/channel-dialog"
import { api, useApi } from "@/lib/api"
import { nicheById } from "@/lib/presets"

export function ChannelAnalyticsPage() {
  const { id = "" } = useParams()
  return <ChannelAnalytics id={id} />
}

/** Analytics for one account; `embedded` drops the page header (used inside the brand window). */
export function ChannelAnalytics({ id, embedded = false }: { id: string; embedded?: boolean }) {
  const [days, setDays] = useState(28)
  const [manualOpen, setManualOpen] = useState(false)
  const data = useApi(() => api.analyticsChannel(id, days), [id, days])
  const d = data.data

  return (
    <>
      <div className="mb-5 flex flex-wrap items-center gap-3">
        {!embedded && <Button variant="ghost" size="icon" asChild aria-label="Back"><Link to="/analytics"><ArrowLeft /></Link></Button>}
        {d && !embedded && <ChannelAvatar c={d} size={44} />}
        <div className="min-w-0 flex-1">
          {!embedded && <h1 className="truncate text-2xl font-semibold tracking-tight">{d?.name ?? "Channel"}</h1>}
          {d && (
            <p className="text-sm text-muted-foreground">
              {PLATFORM_LABEL[d.platform]} · {nicheById(d.niche_id).name} · {d.video_count} videos
              {d.synced_at && ` · synced ${new Date(d.synced_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}`}
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => setManualOpen(true)}><PencilLine /> Add stats</Button>
          {!d?.manual && <SyncButton onDone={data.refresh} />}
        </div>
      </div>

      {data.error && <p className="text-sm text-destructive">{data.error}</p>}
      {d && (() => {
        const na = d.platform.startsWith("youtube") ? "Needs YouTube Analytics" : `Not tracked for ${PLATFORM_LABEL[d.platform]}`
        return (
        <div className="space-y-5">
          <RangePicker value={days} onChange={setDays} />

          {!d.manual && d.connected && !d.has_analytics && (
            <div className="flex flex-wrap items-center gap-3 rounded-xl border bg-card p-3 text-sm">
              <AlertTriangle className="size-4 shrink-0 text-amber-500" />
              <span className="flex-1 text-muted-foreground">
                Basic stats only. Reconnect to allow YouTube Analytics for exact daily views, watch time, average view duration and subscribers gained.
                Also enable the “YouTube Analytics API” in your Google Cloud project.
              </span>
              <Button
                size="sm"
                onClick={async () => {
                  try {
                    window.location.href = (await api.connectChannel(d.id, `/analytics/channels/${d.id}`)).url
                  } catch (e) {
                    toast.error((e as Error).message)
                  }
                }}
              >
                <Link2 /> Reconnect
              </Button>
            </div>
          )}
          {d.analytics_error && <p className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-xs">{d.analytics_error}</p>}
          {d.manual && (
            <p className="rounded-xl border bg-card p-3 text-xs text-muted-foreground">
              {PLATFORM_LABEL[d.platform]} isn't connected to an API yet, so stats come from what you enter with “Add stats”. Daily numbers are the change between entries.
            </p>
          )}

          <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            <KpiTile label="Views" icon={Eye} value={compact.format(d.kpis.views.value)} change={d.kpis.views.change} />
            <KpiTile label="Watch time (hours)" icon={Clock} value={d.exact ? fmtHours(d.kpis.watch_minutes.value) : "—"} change={d.kpis.watch_minutes.change} hint={d.exact ? undefined : na} muted={!d.exact} />
            <KpiTile label={d.platform.startsWith("youtube") ? "Subscribers" : "Followers"} icon={Users} value={d.subscribers != null ? compact.format(d.subscribers) : "—"} hint={d.kpis.subs_net.value ? `${d.kpis.subs_net.value > 0 ? "+" : ""}${compact.format(d.kpis.subs_net.value)} in this period` : "no change in this period"} />
            <KpiTile label="Likes" icon={Heart} value={compact.format(d.kpis.likes.value)} change={d.kpis.likes.change} />
            <KpiTile label="Comments" icon={MessageCircle} value={compact.format(d.kpis.comments.value)} change={d.kpis.comments.change} />
          </div>

          <div className="grid gap-5 xl:grid-cols-2">
            <Card><CardContent className="px-4">
              <TrendChart label="Views" data={d.series.map((r) => ({ day: r.day, value: r.views }))} note={d.exact ? EXACT_NOTE : "Estimated from the change between syncs."} />
            </CardContent></Card>
            <Card><CardContent className="px-4">
              {d.exact ? (
                <TrendChart label="Watch hours" data={d.series.map((r) => ({ day: r.day, value: r.watch_minutes / 60 }))} format={(v) => (v >= 10 ? compact.format(v) : v.toFixed(1))} />
              ) : (
                <TrendChart label={d.platform.startsWith("youtube") ? "Subscribers gained" : "Followers gained"} data={d.series.map((r) => ({ day: r.day, value: Math.max(0, r.subs_net) }))} />
              )}
            </CardContent></Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Videos</CardTitle>
              <CardDescription>Every video on this channel — uploaded by LBRich or not. Newest first.</CardDescription>
            </CardHeader>
            <CardContent>
              <VideosTable rows={d.videos} showChannel={false} days={days} empty={d.manual ? "Add stats for a post to track it here." : "No videos on this channel yet — upload from Content, then Sync now."} />
            </CardContent>
          </Card>
        </div>
        )
      })()}
      {d && (
        <ManualStatsDialog
          open={manualOpen}
          channels={[{ ...d }]}
          defaultChannelId={d.id}
          onClose={() => setManualOpen(false)}
          onSaved={data.refresh}
        />
      )}
    </>
  )
}
