import { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import { formatDistanceToNow } from "date-fns"
import { AlertTriangle, CheckCircle2, ChevronDown, CircleSlash, Loader2, RefreshCw, RotateCcw, Square, XCircle } from "lucide-react"
import { toast } from "sonner"
import { PageHeader } from "@/components/layout/app-layout"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { api, useApi, type FlowHealth, type Job } from "@/lib/api"
import { cn } from "@/lib/utils"

const LABEL: Record<string, string> = {
  "images.flow": "Pictures in Flow", "images.local": "Pictures (local)",
  "cinematic.keyframes": "Cinematic: draw pictures", "cinematic.clips": "Cinematic: make clips",
  "cinematic.cut": "Cinematic: narrate and cut", "cinematic.final": "Cinematic: final edit",
  "explainer.build": "Explainer: build", "explainer.stylelab": "Style lab",
  "lofi.render": "Lo-fi: render", "lofi.preview": "Lo-fi: preview", "lofi.make": "Lo-fi: make",
  "music.flow": "Music in Flow", "music.flow.fill": "Music in Flow (fill)",
  "youtube.upload": "YouTube upload", "social.post": "Social post", "analytics.sync": "Analytics sync",
}
const label = (t: string) => LABEL[t] ?? t

/** Where a job's project lives in the app. */
function projectHref(pid: string | null): string | null {
  if (!pid) return null
  if (pid.startsWith("cinematic-")) return `/cinematic/${pid.slice(10)}`
  if (pid.startsWith("explainer-")) return `/explainers/${pid.slice(10)}`
  return `/content?project=${encodeURIComponent(pid)}`
}

const STATUS: Record<Job["status"], { icon: typeof CheckCircle2; className: string; text: string }> = {
  queued: { icon: Loader2, className: "text-muted-foreground", text: "Waiting" },
  running: { icon: Loader2, className: "text-primary", text: "Running" },
  done: { icon: CheckCircle2, className: "text-emerald-600", text: "Done" },
  failed: { icon: XCircle, className: "text-destructive", text: "Failed" },
  cancelled: { icon: CircleSlash, className: "text-muted-foreground", text: "Cancelled" },
}

type Filter = "active" | "failed" | "all"

export function JobsPage() {
  const [filter, setFilter] = useState<Filter>("active")
  const jobs = useApi(() => api.jobs(filter === "all" ? undefined : filter), [filter])
  const [open, setOpen] = useState<string | null>(null)

  // Active jobs change every second; keep the list fresh while this page is open
  useEffect(() => {
    const t = setInterval(() => jobs.refresh(), filter === "active" ? 2000 : 8000)
    return () => clearInterval(t)
  }, [filter]) // eslint-disable-line react-hooks/exhaustive-deps

  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); toast.success(ok); jobs.refresh() } catch (e) { toast.error((e as Error).message) }
  }

  const chip = (f: Filter, text: string) => (
    <button type="button" onClick={() => setFilter(f)} aria-pressed={filter === f}
      className={cn("rounded-full border px-3 py-1 text-sm transition-colors", filter === f ? "border-primary bg-primary text-primary-foreground" : "hover:bg-accent")}>
      {text}
    </button>
  )

  return (
    <>
      <PageHeader title="Jobs" description="Everything LBRich is doing in the background: follow it, stop it, or run it again." />
      <FlowHealthCard />

      <div className="mb-3 flex gap-1.5">
        {chip("active", "Running & waiting")}
        {chip("failed", "Failed")}
        {chip("all", "All recent")}
      </div>

      {!jobs.data && !jobs.error && <Loader2 className="animate-spin text-muted-foreground" />}
      {jobs.error && <p className="text-sm text-destructive">{jobs.error}</p>}
      {jobs.data?.length === 0 && (
        <Card className="p-8 text-center text-sm text-muted-foreground">
          {filter === "active" ? "Nothing is running right now." : filter === "failed" ? "No failed jobs." : "No jobs yet."}
        </Card>
      )}
      {/* contain: long error messages are cut with "…" instead of widening the whole page */}
      <div className="space-y-2 [contain:inline-size]">
        {jobs.data?.map((j) => {
          const st = STATUS[j.status] ?? STATUS.failed
          const href = projectHref(j.project_id)
          const active = j.status === "queued" || j.status === "running"
          return (
            <Card key={j.id} className="gap-2 p-3">
              <div className="flex flex-wrap items-center gap-3">
                <st.icon className={cn("size-4 shrink-0", st.className, active && "animate-spin")} />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-baseline gap-x-2">
                    <span className="font-medium">{label(j.type)}</span>
                    {href && <Link to={href} className="truncate text-xs text-muted-foreground hover:underline">{j.project_id}</Link>}
                  </div>
                  <div className={cn("truncate text-sm", j.status === "failed" ? "text-destructive" : "text-muted-foreground")}>
                    {j.cancel_requested && active ? "Stopping at the next safe point…" : j.message || st.text}
                  </div>
                </div>
                <span className="text-xs text-muted-foreground" title={j.created_at}>
                  {st.text}{j.created_at ? ` · ${formatDistanceToNow(new Date(j.created_at), { addSuffix: true })}` : ""}
                </span>
                {active && (
                  <Button size="sm" variant="outline" disabled={j.cancel_requested} onClick={() =>
                    act(() => api.cancelJob(j.id), j.status === "queued" ? "Cancelled" : "Stopping: it ends at the next safe point")}>
                    <Square /> Cancel
                  </Button>
                )}
                {(j.status === "failed" || j.status === "cancelled") && (
                  <Button size="sm" variant="outline" onClick={() => act(() => api.retryJob(j.id), "Started again")}>
                    <RotateCcw /> Retry
                  </Button>
                )}
                {j.error && (
                  <Button size="icon-sm" variant="ghost" aria-label="Show details" onClick={() => setOpen(open === j.id ? null : j.id)}>
                    <ChevronDown className={cn("transition-transform", open === j.id && "rotate-180")} />
                  </Button>
                )}
              </div>
              {active && <Progress value={j.progress} />}
              {open === j.id && j.error && (
                <pre className="max-h-64 overflow-auto rounded-md bg-muted p-2 text-xs whitespace-pre-wrap">{j.error}</pre>
              )}
            </Card>
          )
        })}
      </div>
      <p className="mt-4 text-xs text-muted-foreground">
        Cancel stops a job at its next safe point and keeps what's already finished. Pictures or clips Flow is already
        making when you cancel still finish in Flow (and use their credits); they just aren't collected.
      </p>
    </>
  )
}

/** Can Flow jobs work right now? Each line says what's wrong and the button fixes the usual cause. */
function FlowHealthCard() {
  const h = useApi(() => api.flowHealth(), [])
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    const t = setInterval(() => h.refresh(), 15000)
    return () => clearInterval(t)
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const relaunch = async () => {
    setBusy(true)
    try { await api.flowRelaunch(); toast.success("Flow Chrome restarted"); h.refresh() }
    catch (e) { toast.error((e as Error).message) }
    finally { setBusy(false) }
  }

  const d: FlowHealth | null = h.data
  const rows: { ok: boolean | null; text: string }[] = d ? [
    { ok: d.chrome_running, text: d.chrome_running ? `Flow Chrome is running${d.chrome_version ? ` (${d.chrome_version})` : ""}` : "Flow Chrome isn't running: it starts by itself with the next Flow job" },
    { ok: d.control_ok, text: d.control_ok === null ? "LBRich's control of it: not checked" : d.control_ok ? "LBRich can control it" :
      "LBRich can't control it. Usually Chrome updated itself (“Relaunch to update”): press Relaunch Flow Chrome" },
    { ok: d.signed_in, text: d.signed_in ? "Signed in to Flow" : d.signed_in === false ? "Not signed in to Flow (as last seen): sign in from Settings → Google Flow" : "Sign-in not checked yet" },
  ] : []
  const bad = rows.some((r) => r.ok === false && r.text.startsWith("LBRich can't"))

  return (
    <Card className={cn("mb-5 gap-3 p-4", bad && "border-destructive/50")}>
      <div className="flex items-center gap-2">
        <h2 className="flex-1 font-semibold">Google Flow</h2>
        <Button size="sm" variant="ghost" onClick={() => h.refresh()} aria-label="Check again"><RefreshCw /></Button>
        <Button size="sm" variant={bad ? "default" : "outline"} disabled={busy || !!d?.busy} onClick={relaunch}
          title={d?.busy ? "A Flow job is running" : "Quit and reopen the Flow Chrome. You stay signed in."}>
          {busy ? <Loader2 className="animate-spin" /> : <RotateCcw />} Relaunch Flow Chrome
        </Button>
      </div>
      {!d && !h.error && <Loader2 className="animate-spin text-muted-foreground" />}
      {h.error && <p className="text-sm text-destructive">{h.error}</p>}
      {d && (
        <ul className="space-y-1 text-sm">
          {rows.map((r) => (
            <li key={r.text} className="flex items-start gap-2">
              {r.ok ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-emerald-600" />
                : r.ok === false ? <AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-600" />
                  : <CircleSlash className="mt-0.5 size-4 shrink-0 text-muted-foreground" />}
              <span>{r.text}</span>
            </li>
          ))}
          {d.running_job && (
            <li className="flex items-start gap-2">
              <Loader2 className="mt-0.5 size-4 shrink-0 animate-spin text-primary" />
              <span>Busy: {label(d.running_job.type)}: {d.running_job.message}</span>
            </li>
          )}
        </ul>
      )}
      {d && d.recent_errors.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted-foreground">Flow's recent refusals ({d.recent_errors.length})</summary>
          <ul className="mt-2 space-y-1 text-xs text-muted-foreground">
            {d.recent_errors.map((e, i) => (
              <li key={i}><span className="font-mono">{e.at}</span> · <b>{e.kind}</b> · {e.text}</li>
            ))}
          </ul>
        </details>
      )}
    </Card>
  )
}
