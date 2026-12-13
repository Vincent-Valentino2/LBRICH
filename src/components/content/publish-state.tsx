import { useState } from "react"
import { Link } from "react-router-dom"
import { AlertTriangle, CheckCircle2, CloudUpload, Hand, Loader2, RefreshCw, Timer, UserRound } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { api, type Content, type PublishStateId } from "@/lib/api"
import { cn } from "@/lib/utils"

/** Colour and icon per publish state: green = will go out on its own, amber = needs you, red = failed. */
export const PUBLISH_STYLE: Record<PublishStateId, { icon: typeof CloudUpload; className: string; dot: string }> = {
  none: { icon: Timer, className: "text-muted-foreground", dot: "bg-muted-foreground/40" },
  queued: { icon: CloudUpload, className: "text-sky-600 dark:text-sky-300", dot: "bg-sky-500" },
  uploading: { icon: Loader2, className: "text-sky-600 dark:text-sky-300", dot: "bg-sky-500" },
  uploaded: { icon: CheckCircle2, className: "text-emerald-600 dark:text-emerald-300", dot: "bg-emerald-500" },
  published: { icon: CheckCircle2, className: "text-emerald-600 dark:text-emerald-300", dot: "bg-emerald-500" },
  needs_signin: { icon: UserRound, className: "text-amber-600 dark:text-amber-300", dot: "bg-amber-500" },
  no_channel: { icon: AlertTriangle, className: "text-amber-600 dark:text-amber-300", dot: "bg-amber-500" },
  manual: { icon: Hand, className: "text-amber-600 dark:text-amber-300", dot: "bg-amber-500" },
  too_late: { icon: AlertTriangle, className: "text-destructive", dot: "bg-destructive" },
  failed: { icon: AlertTriangle, className: "text-destructive", dot: "bg-destructive" },
}

/** Needs the user to do something before it can go out. */
export const needsAction = (c: Content) => ["needs_signin", "no_channel", "manual", "too_late", "failed"].includes(c.publish?.state ?? "none")

/** A one-line status with its fix button, for scheduled videos. */
export function PublishLine({ c, onChanged, compact }: { c: Content; onChanged?: (c: Content) => void; compact?: boolean }) {
  const [busy, setBusy] = useState(false)
  const p = c.publish
  if (!p || p.state === "none") return null
  const S = PUBLISH_STYLE[p.state]
  const retry = async () => {
    setBusy(true)
    try {
      const n = await api.retryPublish(c.id)
      onChanged?.(n)
      toast(n.publish?.label ?? "Checked")
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className={cn("space-y-1", compact ? "text-[11px]" : "text-xs")}>
      <div className={cn("flex items-center gap-1.5 font-medium", S.className)}>
        <S.icon className={cn("size-3.5 shrink-0", p.state === "uploading" && "animate-spin")} /> {p.label}
      </div>
      {p.problem && !compact && <p className="text-muted-foreground [overflow-wrap:anywhere]">{p.problem}</p>}
      {!compact && p.fix && (
        <div className="flex flex-wrap gap-1.5">
          {p.fix === "sign_in" && <Button size="sm" variant="outline" className="h-7" asChild><Link to="/channels">Sign in on Brands</Link></Button>}
          {p.fix === "pick_channel" && <Button size="sm" variant="outline" className="h-7" asChild><Link to={`/content?open=${c.id}`}>Pick a channel</Link></Button>}
          {p.fix === "reschedule" && <Button size="sm" variant="outline" className="h-7" asChild><Link to="/planner">Pick a new time</Link></Button>}
          {p.fix === "retry" && <Button size="sm" variant="outline" className="h-7" disabled={busy} onClick={retry}>{busy ? <Loader2 className="animate-spin" /> : <RefreshCw />} Try again</Button>}
        </div>
      )}
    </div>
  )
}
