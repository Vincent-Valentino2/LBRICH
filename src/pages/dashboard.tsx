import { Link } from "react-router-dom"
import { ArrowRight, CalendarClock, Hammer, Inbox, Send, WandSparkles } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { PageHeader } from "@/components/layout/app-layout"
import { ProjectCard, stageMeta } from "@/components/projects/project-bits"
import { needsAction, PublishLine } from "@/components/content/publish-state"
import { api, useApi } from "@/lib/api"
import { nicheById } from "@/lib/presets"
import { cn } from "@/lib/utils"

/** The studio at a glance: what's being made, what's finished but not out, and what goes out next. */
export function DashboardPage() {
  const projects = useApi(() => api.overviewProjects(), [])
  const scheduled = useApi(() => api.content({ status: "scheduled" }), [])
  const stats = useApi(() => api.contentStats(), [])
  const channels = useApi(() => api.channels(), [])

  const all = projects.data ?? []
  const active = all.filter((p) => p.stage !== "finished")
  const unscheduled = all.filter((p) => p.stage === "finished" && !p.outputs.scheduled && !p.outputs.published)
  const ready = stats.data ? stats.data.by_status.ready ?? 0 : null
  const upcoming = [...(scheduled.data ?? [])].filter((c) => c.scheduled_at).sort((a, b) => a.scheduled_at!.localeCompare(b.scheduled_at!)).slice(0, 6)

  const tiles = [
    { label: "In progress", value: projects.data ? active.length : "—", icon: Hammer, to: "/videos?stage=active" },
    { label: "Finished, not scheduled", value: ready ?? "—", icon: Inbox, to: "/content?status=ready" },
    { label: "Scheduled", value: stats.data ? stats.data.by_status.scheduled ?? 0 : "—", icon: CalendarClock, to: "/content?status=scheduled" },
    { label: "Published", value: stats.data ? stats.data.by_status.published ?? 0 : "—", icon: Send, to: "/content?status=published" },
  ]
  const todo = [...active, ...unscheduled]
  const stuck = (scheduled.data ?? []).filter(needsAction)

  return (
    <>
      <PageHeader
        title="Dashboard"
        description="What you're making, what's ready to go out, and what's next."
        actions={<Button asChild><Link to="/create"><WandSparkles /> New video</Link></Button>}
      />

      <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {tiles.map((t) => (
          <Link key={t.label} to={t.to}>
            <Card className="gap-1 py-4 transition-colors hover:bg-accent/40">
              <CardContent className="px-4">
                <div className="flex items-center justify-between text-xs text-muted-foreground">{t.label}<t.icon className="size-4" /></div>
                <div className="mt-1 text-2xl font-semibold tabular-nums">{t.value}</div>
              </CardContent>
            </Card>
          </Link>
        ))}
      </div>

      {stuck.length > 0 && (
        <Card className="mb-6 flex-row items-center gap-3 border-amber-500/40 bg-amber-500/5 px-4 py-3 text-sm">
          <span className="flex-1">
            <b>{stuck.length} scheduled video{stuck.length === 1 ? "" : "s"} can't go out on {stuck.length === 1 ? "its" : "their"} own</b>
            <span className="text-muted-foreground"> · {stuck[0].publish?.problem}</span>
          </span>
          <Button size="sm" variant="outline" asChild><Link to="/planner">Open Planner</Link></Button>
        </Card>
      )}

      <div className="mb-8 grid gap-4 lg:grid-cols-[3fr_2fr]">
        <Card className="gap-2">
          <CardHeader><CardTitle className="text-base">Do next</CardTitle></CardHeader>
          <CardContent className="space-y-1">
            {projects.data && todo.length === 0 && <p className="text-sm text-muted-foreground">Nothing waiting. Start a new video.</p>}
            {todo.slice(0, 8).map((p) => {
              const N = nicheById(p.format)
              const st = stageMeta(p.stage)
              return (
                <Link key={`${p.format}-${p.id}`} to={p.stage === "finished" ? `/content?project=${encodeURIComponent(p.content_project_id)}` : p.href}
                  className="flex items-center gap-3 rounded-md p-2 hover:bg-accent">
                  <span className={cn("flex size-8 shrink-0 items-center justify-center rounded-md bg-gradient-to-br text-white", N.gradient)}><N.icon className="size-4" /></span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium">{p.title}</span>
                    <span className="block truncate text-xs text-primary">{p.next}</span>
                  </span>
                  <span className={cn("shrink-0 rounded px-1.5 py-0.5 text-[11px]", st.className)}>{st.label}</span>
                  <ArrowRight className="size-4 shrink-0 text-muted-foreground" />
                </Link>
              )
            })}
          </CardContent>
        </Card>
        <Card className="gap-2">
          <CardHeader><CardTitle className="text-base">Going out next</CardTitle></CardHeader>
          <CardContent className="space-y-1">
            {scheduled.data && upcoming.length === 0 && (
              <p className="text-sm text-muted-foreground">Nothing scheduled. Pick a finished video and give it a date.</p>
            )}
            {upcoming.map((c) => (
              <Link key={c.id} to={`/content?open=${c.id}`} className="flex items-center gap-3 rounded-md p-2 hover:bg-accent">
                <div className="aspect-video w-16 shrink-0 overflow-hidden rounded bg-muted">
                  {c.thumbnail_url && <img src={c.thumbnail_url} alt="" className="size-full object-cover" />}
                </div>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-medium">{c.title}</span>
                  <span className="block text-xs text-muted-foreground">
                    {new Date(c.scheduled_at!).toLocaleString(undefined, { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}
                  </span>
                  <PublishLine c={c} compact />
                </span>
              </Link>
            ))}
          </CardContent>
        </Card>
      </div>

      <div className="mb-3 flex items-end justify-between">
        <h2 className="text-lg font-semibold">Recent projects</h2>
        <Button variant="ghost" size="sm" asChild><Link to="/videos">All projects <ArrowRight /></Link></Button>
      </div>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {all.slice(0, 4).map((p) => <ProjectCard key={`${p.format}-${p.id}`} p={p} channel={channels.data?.find((c) => c.id === p.channel_id)} onChanged={projects.refresh} />)}
      </div>
    </>
  )
}
