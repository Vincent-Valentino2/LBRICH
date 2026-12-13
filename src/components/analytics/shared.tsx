import { useState } from "react"
import { Link } from "react-router-dom"
import { ExternalLink, Loader2, RefreshCw } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Sparkline } from "@/components/charts/trend-chart"
import { PLATFORM_LABEL } from "@/components/channels/channel-dialog"
import { compact } from "@/components/analytics/kpi"
import { api, useJob, type ChannelStatsRow, type VideoStatsRow } from "@/lib/api"
import { cn } from "@/lib/utils"

export const RANGES = [7, 28, 90, 365]

export function RangePicker({ value, onChange }: { value: number; onChange: (d: number) => void }) {
  return (
    <div className="inline-flex rounded-full border bg-card p-0.5">
      {RANGES.map((d) => (
        <button
          key={d}
          type="button"
          onClick={() => onChange(d)}
          className={cn("rounded-full px-3 py-1 text-sm transition-colors", value === d ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground")}
        >
          {d === 365 ? "1 year" : `${d} days`}
        </button>
      ))}
    </div>
  )
}

export function SyncButton({ onDone }: { onDone: () => void }) {
  const [jobId, setJobId] = useState<string>()
  const job = useJob(jobId, (j) => {
    setJobId(undefined)
    onDone()
    if (j.status === "done") {
      const chans = (j.result.channels as { channel: string; warnings?: string[]; error?: string }[]) ?? []
      const errors = chans.filter((c) => c.error)
      if (errors.length) toast.error(`${errors.length} channel(s) failed: ${errors.map((e) => `${e.channel}: ${e.error}`).join("; ")}`, { duration: 12000 })
      else toast.success(j.message)
    } else toast.error(j.message || "Sync failed")
  })
  return (
    <Button
      variant="outline"
      onClick={async () => {
        try {
          setJobId((await api.analyticsSync()).id)
        } catch (e) {
          toast.error((e as Error).message)
        }
      }}
      disabled={!!jobId}
    >
      {jobId ? <Loader2 className="animate-spin" /> : <RefreshCw />} {jobId ? job?.message || "Syncing…" : "Sync now"}
    </Button>
  )
}

export function ChannelAvatar({ c, size = 32 }: { c: Pick<ChannelStatsRow, "avatar_url" | "name" | "color">; size?: number }) {
  return c.avatar_url ? (
    <img src={c.avatar_url} alt="" referrerPolicy="no-referrer" className="shrink-0 rounded-full" style={{ width: size, height: size }} />
  ) : (
    <span className="flex shrink-0 items-center justify-center rounded-full text-xs font-semibold text-white" style={{ width: size, height: size, background: c.color }}>
      {c.name.slice(0, 1).toUpperCase()}
    </span>
  )
}

export function VideosTable({ rows, channels, showChannel = true, days, empty }: { rows: VideoStatsRow[]; channels?: ChannelStatsRow[]; showChannel?: boolean; days?: number; empty: string }) {
  if (!rows.length) return <p className="py-6 text-center text-sm text-muted-foreground">{empty}</p>
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-xs text-muted-foreground">
          <tr className="border-b">
            <th className="py-2 pr-3 text-left font-medium">Video</th>
            {showChannel && <th className="hidden px-3 py-2 text-left font-medium lg:table-cell">Channel</th>}
            <th className="px-3 py-2 text-right font-medium whitespace-nowrap">{days ? `Views (${days === 365 ? "1y" : `${days}d`})` : "Views in range"}</th>
            <th className="hidden px-3 py-2 text-right font-medium whitespace-nowrap sm:table-cell">Lifetime views</th>
            <th className="hidden px-3 py-2 text-right font-medium sm:table-cell">Likes</th>
            <th className="hidden px-3 py-2 text-left font-medium md:table-cell">Trend</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((v) => {
            const ch = channels?.find((c) => c.id === v.channel_id)
            return (
              <tr key={v.id} className="border-b last:border-0 hover:bg-muted/50">
                <td className="py-2 pr-3">
                  <Link to={`/analytics/videos/${v.id}`} className="flex min-w-0 items-center gap-3">
                    {v.thumbnail_url ? (
                      <img src={v.thumbnail_url} alt="" referrerPolicy="no-referrer" className="aspect-video w-16 shrink-0 rounded-md object-cover sm:w-24" loading="lazy" />
                    ) : (
                      <span className="aspect-video w-16 shrink-0 rounded-md bg-muted sm:w-24" />
                    )}
                    <span className="min-w-0">
                      <span className="line-clamp-2 font-medium">{v.title || "Untitled"}</span>
                      <span className="text-xs text-muted-foreground">
                        {v.published_at ? new Date(v.published_at).toLocaleDateString(undefined, { dateStyle: "medium" }) : "—"}
                        {v.source === "manual" && " · manual stats"}
                      </span>
                    </span>
                  </Link>
                </td>
                {showChannel && (
                  <td className="hidden px-3 py-2 text-xs whitespace-nowrap lg:table-cell">
                    {ch ? <span className="flex items-center gap-1.5"><span className="size-2 rounded-full" style={{ background: ch.color }} />{ch.name}</span> : PLATFORM_LABEL[v.platform]}
                  </td>
                )}
                <td className="px-3 py-2 text-right tabular-nums">{compact.format(v.range_views)}</td>
                <td className="hidden px-3 py-2 text-right tabular-nums sm:table-cell">{compact.format(v.lifetime.views)}</td>
                <td className="hidden px-3 py-2 text-right tabular-nums sm:table-cell">{compact.format(v.lifetime.likes)}</td>
                <td className="hidden px-3 py-2 md:table-cell"><Sparkline values={v.spark} /></td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

export function OpenLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <Button variant="outline" size="sm" asChild>
      <a href={href} target="_blank" rel="noreferrer"><ExternalLink /> {children}</a>
    </Button>
  )
}
