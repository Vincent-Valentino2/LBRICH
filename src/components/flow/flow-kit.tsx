/**
 * The shared look of every format's flow (Explainer, Cinematic, Lo-Fi): the same header, the same
 * numbered step list, the same setup cards and the same action bar. Each format keeps its own steps;
 * only the colour (the format's gradient) changes.
 */
import { useState } from "react"
import { Link } from "react-router-dom"
import { ArrowLeft, Check, ChevronDown, Loader2, Lock } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Progress } from "@/components/ui/progress"
import { nicheById } from "@/lib/presets"
import { cn } from "@/lib/utils"

/** Header of a format page: format colour bar, icon, title, facts, actions, and optional tabs. */
export function FlowHeader({ format, title, meta, back, actions, tabs }: {
  format: string
  title: React.ReactNode
  meta?: React.ReactNode
  back?: string
  actions?: React.ReactNode
  tabs?: { value: string; onChange: (v: string) => void; items: { id: string; label: string; icon?: typeof Check; dot?: boolean }[] }
}) {
  const N = nicheById(format)
  return (
    <div className="mb-5 overflow-hidden rounded-2xl border bg-card">
      <div className={cn("h-1.5 bg-gradient-to-r", N.gradient)} />
      <div className="flex flex-wrap items-center gap-3 p-4">
        {back && <Button variant="ghost" size="icon" asChild aria-label="Back"><Link to={back}><ArrowLeft /></Link></Button>}
        <div className={cn("flex size-11 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br text-white shadow-sm", N.gradient)}>
          <N.icon className="size-5" />
        </div>
        <div className="min-w-[14rem] flex-1">
          <div className="text-[11px] font-medium tracking-wide text-muted-foreground uppercase">{N.name}</div>
          <h1 className="truncate text-xl font-semibold tracking-tight sm:text-2xl">{title}</h1>
          {meta && <div className="truncate text-sm text-muted-foreground">{meta}</div>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {tabs && (
        <nav className="flex gap-1 overflow-x-auto border-t px-3">
          {tabs.items.map((t) => (
            <button key={t.id} type="button" onClick={() => tabs.onChange(t.id)}
              className={cn("flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-sm transition-colors",
                tabs.value === t.id ? "border-primary font-medium text-foreground" : "border-transparent text-muted-foreground hover:text-foreground")}>
              {t.icon && <t.icon className="size-4" />} {t.label}
              {t.dot && <span className="size-1.5 rounded-full bg-amber-500" />}
            </button>
          ))}
        </nav>
      )}
    </div>
  )
}

export type FlowStep = {
  id: string
  icon: typeof Check
  title: string
  /** Short fact on the right, e.g. "12/36 pictures". */
  status: string
  done: boolean
  /** Can't start yet: an earlier step isn't done. */
  locked?: boolean
  body?: React.ReactNode
  actions?: React.ReactNode
}

/**
 * Numbered steps from start to finished video. The first step that isn't done is open with its
 * button; click any step to open it. A running job shows its progress inside its step.
 */
export function FlowSteps({ steps, running, job, title = "Steps" }: {
  steps: FlowStep[]
  running?: string
  job?: { progress: number; message: string } | null
  title?: string
}) {
  const current = running ?? steps.find((s) => !s.done)?.id ?? steps[steps.length - 1]?.id
  const [expanded, setExpanded] = useState<string | null>(null)
  const shown = expanded ?? current
  const doneCount = steps.filter((s) => s.done).length

  return (
    <div className="mb-6 overflow-hidden rounded-2xl border bg-card">
      <div className="flex items-center gap-3 border-b px-4 py-3">
        <h2 className="font-medium">{title}</h2>
        <span className="text-xs text-muted-foreground">{doneCount} of {steps.length} done</span>
        <div className="ml-auto flex w-40 gap-1">
          {steps.map((s) => (
            <span key={s.id} className={cn("h-1.5 flex-1 rounded-full", s.done ? "bg-emerald-500" : s.id === current ? "bg-primary" : "bg-muted")} />
          ))}
        </div>
      </div>
      <div className="divide-y">
        {steps.map((st, i) => {
          const isOpen = shown === st.id
          const isRunning = running === st.id && !!job
          const isCurrent = st.id === current && !st.done
          return (
            <div key={st.id} className={cn("px-4 py-3 transition-colors", isOpen && "bg-muted/30")}>
              <div className="flex items-center gap-3">
                <button type="button" onClick={() => setExpanded(isOpen ? null : st.id)} className="flex min-w-0 flex-1 items-center gap-3 text-left">
                  <span className={cn("flex size-7 shrink-0 items-center justify-center rounded-full border text-xs font-medium",
                    st.done ? "border-emerald-500 bg-emerald-500 text-white" : isCurrent ? "border-primary bg-primary text-primary-foreground" : "text-muted-foreground")}>
                    {isRunning ? <Loader2 className="size-3.5 animate-spin" /> : st.done ? <Check className="size-3.5" /> : st.locked ? <Lock className="size-3" /> : i + 1}
                  </span>
                  <st.icon className={cn("size-4 shrink-0", st.locked ? "text-muted-foreground/60" : "text-muted-foreground")} />
                  <span className={cn("font-medium", st.locked && "text-muted-foreground")}>{st.title}</span>
                  {isCurrent && !isRunning && <span className="rounded-full bg-primary/10 px-2 py-0.5 text-[10px] font-medium text-primary uppercase">Next</span>}
                  {isRunning && <span className="rounded-full bg-primary/10 px-2 py-0.5 text-[10px] font-medium text-primary uppercase">Working</span>}
                  <span className="ml-auto truncate text-xs text-muted-foreground">{st.status}</span>
                  <ChevronDown className={cn("size-4 shrink-0 text-muted-foreground transition-transform", isOpen && "rotate-180")} />
                </button>
                {!isOpen && !st.locked && !st.done && st.actions && <div className="flex shrink-0 gap-2">{st.actions}</div>}
              </div>
              {isOpen && (
                <div className="mt-3 space-y-3 pl-10">
                  {isRunning && job && (
                    <div className="space-y-1">
                      <div className="flex justify-between text-xs text-muted-foreground">
                        <span className="truncate">{job.message || "Starting…"}</span><span className="tabular-nums">{Math.round(job.progress)}%</span>
                      </div>
                      <Progress value={job.progress} />
                    </div>
                  )}
                  {st.body}
                  {st.locked ? (
                    <p className="text-xs text-muted-foreground"><Lock className="mr-1 inline size-3" />Finish the steps above first.</p>
                  ) : st.actions && <div className="flex flex-wrap gap-2">{st.actions}</div>}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

/** One numbered card of a setup form ("1 · What kind of story?"). */
export function FlowSection({ n, title, description, aside, children, className }: {
  n?: number; title: string; description?: string; aside?: React.ReactNode; children: React.ReactNode; className?: string
}) {
  return (
    <section className={cn("rounded-2xl border bg-card p-5", className)}>
      <div className="mb-4 flex items-start gap-3">
        {n !== undefined && <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-medium text-primary-foreground">{n}</span>}
        <div className="min-w-0 flex-1">
          <h2 className="font-medium leading-6">{title}</h2>
          {description && <p className="text-sm text-muted-foreground">{description}</p>}
        </div>
        {aside}
      </div>
      <div className="space-y-3">{children}</div>
    </section>
  )
}

/** The bar at the bottom of a setup form: a summary of what will happen, and the one main button. */
export function FlowActionBar({ children, action }: { children: React.ReactNode; action: React.ReactNode }) {
  return (
    <div className="sticky bottom-0 z-10 -mx-1 mt-2 flex flex-wrap items-center gap-3 rounded-2xl border bg-background/95 p-3 px-4 shadow-sm backdrop-blur">
      <div className="min-w-0 flex-1 text-sm">{children}</div>
      {action}
    </div>
  )
}
