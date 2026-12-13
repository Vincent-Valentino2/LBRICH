import { useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import { Check, Copy, Loader2, MessageCircleQuestion, RefreshCw, RotateCcw, Sparkles, Square, Wand2 } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Progress } from "@/components/ui/progress"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { api, useJob, type ClaudeStatus, type ScriptDraft, type ScriptFormat, type ScriptQuestion } from "@/lib/api"
import { cn } from "@/lib/utils"

const MODEL_NAMES: Record<string, string> = { "": "Your CLI's default", opus: "Opus (best writing)", sonnet: "Sonnet (faster)", haiku: "Haiku (fastest)" }

/** Is the Claude CLI there and signed in? Shows how to fix it when not. Used here and on the Settings page. */
export function ClaudeSetup({ status, onRecheck, showModel = false }: { status: ClaudeStatus | null; onRecheck: () => void; showModel?: boolean }) {
  const [model, setModel] = useState<string>()
  if (!status) return <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" /> Checking Claude…</p>
  const ok = status.installed && status.signed_in
  const cmd = status.installed ? "claude auth login" : "curl -fsSL https://claude.ai/install.sh | bash"
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 rounded-xl border bg-muted/40 p-3 text-sm">
        <span className={cn("size-2 rounded-full", ok ? "bg-emerald-500" : "bg-amber-500")} />
        <span className="flex-1">
          <span className="font-medium">Claude</span>{" "}
          <span className="text-muted-foreground">
            {ok ? `ready · Claude Code ${status.version ?? ""}${status.auth ? ` · ${status.auth}` : ""}`
              : status.installed ? "installed, but not signed in" : "Claude Code isn't installed"}
          </span>
        </span>
        <Button variant="ghost" size="sm" onClick={onRecheck}><RefreshCw /> Check again</Button>
      </div>
      {!ok && (
        <div className="space-y-2 rounded-xl border border-amber-500/40 bg-amber-500/5 p-3 text-sm">
          <p>{status.installed
            ? "LBRich uses your own Claude subscription through the Claude Code CLI. Sign it in once: open Terminal, run this, and follow the browser window."
            : "LBRich writes scripts with the Claude Code CLI. Install it once in Terminal:"}</p>
          <div className="flex items-center gap-2">
            <code className="flex-1 rounded bg-muted px-2 py-1.5 font-mono text-xs">{cmd}</code>
            <Button variant="outline" size="sm" onClick={() => { navigator.clipboard?.writeText(cmd); toast.success("Copied. Paste it into Terminal") }}><Copy /> Copy</Button>
          </div>
          <p className="text-xs text-muted-foreground">Then press <b>Check again</b>. (Signing in to the Claude desktop app doesn't sign in the CLI.)</p>
        </div>
      )}
      {showModel && (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span className="text-muted-foreground">Model for writing</span>
          <Select value={(model ?? status.model) || "default"} onValueChange={async (picked) => {
            const v = picked === "default" ? "" : picked
            setModel(v)
            try { await api.setClaudeModel(v); toast.success(`Scripts will be written with ${MODEL_NAMES[v] ?? v}`) } catch (e) { toast.error((e as Error).message) }
          }}>
            <SelectTrigger className="w-56"><SelectValue /></SelectTrigger>
            <SelectContent>{status.models.map((m) => <SelectItem key={m || "default"} value={m || "default"}>{MODEL_NAMES[m] ?? m}</SelectItem>)}</SelectContent>
          </Select>
        </div>
      )}
    </div>
  )
}

/** The CLI status; `recheck` asks the backend to look again (not the 30 s cache). */
export function useClaudeStatus() {
  const [data, setData] = useState<ClaudeStatus | null>(null)
  const load = (fresh: boolean) => api.claudeStatus(fresh).then(setData).catch((e: Error) => toast.error(e.message))
  useEffect(() => { load(false) }, [])
  return { data, recheck: () => { setData(null); load(true) } }
}

type Request = { brief: Record<string, unknown>; format_prompt?: string; channel_id?: string | null; rewrite_of?: string }

/**
 * Claude asks a few questions about the brief, you answer, Claude writes the pack and LBRich imports it.
 * The draft id is kept in localStorage, so leaving the page and coming back carries on where it was.
 */
export function ClaudeWriter({ format, build, ready, notReadyText, storageKey, onDone, startLabel }: {
  format: ScriptFormat
  build: () => Request
  ready: boolean
  notReadyText?: string
  storageKey?: string // a separate saved draft, e.g. one per project for rewrites
  onDone?: (d: ScriptDraft) => void // instead of opening the new project
  startLabel?: string
}) {
  const nav = useNavigate()
  const key = storageKey ?? `lbrich.writer.${format}`
  const status = useClaudeStatus()
  const [draft, setDraft] = useState<ScriptDraft | null>(null)
  const [jobId, setJobId] = useState<string>()
  const [answers, setAnswers] = useState<Record<string, string | string[]>>({})
  const [custom, setCustom] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const job = useJob(jobId)

  // pick up a draft from an earlier visit
  useEffect(() => {
    const id = localStorage.getItem(key)
    if (!id) return
    api.scriptDraft(id).then(async ({ draft: d }) => {
      if (d.status === "done") { localStorage.removeItem(key); return }
      setDraft(d)
      setAnswers(d.answers ?? {})
      if (d.status === "asking" || d.status === "writing") {
        const jobs = await api.projectJobs(`script-${d.id}`).catch(() => [])
        const live = jobs.find((j) => j.status === "queued" || j.status === "running")
        if (live) setJobId(live.id)
      }
    }).catch(() => localStorage.removeItem(key))
  }, [key])

  // follow the draft while Claude works
  useEffect(() => {
    if (!draft || (draft.status !== "asking" && draft.status !== "writing")) return
    const t = setInterval(async () => {
      try {
        const { draft: d } = await api.scriptDraft(draft.id)
        if (d.status === draft.status) return
        setDraft(d)
        if (d.status === "done" && d.result) {
          localStorage.removeItem(key)
          if (onDone) onDone(d)
          else {
            toast.success(`Claude wrote “${d.result.title}”${d.result.count && d.result.count > 1 ? ` and ${d.result.count - 1} more` : ""}`)
            nav(d.result.url)
          }
        }
      } catch { /* backend restarting: keep trying */ }
    }, 1500)
    return () => clearInterval(t)
  }, [draft, key, nav, onDone])

  const start = async (skip: boolean) => {
    setBusy(true)
    try {
      const r = await api.newScript({ format, ...build(), skip_questions: skip })
      localStorage.setItem(key, r.draft.id)
      setDraft(r.draft)
      setAnswers({})
      setCustom({})
      setJobId(r.job?.id)
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const write = async (skip = false) => {
    if (!draft) return
    setBusy(true)
    try {
      const all: Record<string, string | string[]> = { ...answers }
      for (const [k, v] of Object.entries(custom)) {
        if (!v.trim()) continue
        const cur = all[k]
        all[k] = Array.isArray(cur) ? [...cur, v.trim()] : v.trim()
      }
      const r = await api.answerScript(draft.id, skip ? {} : all, skip)
      setDraft(r.draft)
      setJobId(r.job?.id)
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const askAgain = async () => {
    if (!draft) return
    const r = await api.askScriptAgain(draft.id)
    setDraft(r.draft)
    setAnswers({})
    setJobId(r.job?.id)
  }

  const reset = () => { localStorage.removeItem(key); setDraft(null); setJobId(undefined); setAnswers({}); setCustom({}) }
  const cancel = async () => { if (jobId) { await api.cancelJob(jobId); toast("Stopping Claude…") } }

  const st = status.data
  if (!st || !st.installed || !st.signed_in) {
    return <ClaudeSetup status={st ?? null} onRecheck={status.recheck} />
  }

  // working
  if (draft && (draft.status === "asking" || draft.status === "writing")) {
    const pct = job?.progress ?? 3
    return (
      <div className="space-y-3 rounded-xl border p-4">
        <div className="flex items-center gap-2 text-sm font-medium">
          <Loader2 className="size-4 animate-spin" />
          {draft.status === "asking" ? "Claude is reading your brief and thinking of questions…" : "Claude is writing the script…"}
        </div>
        <Progress value={pct} />
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          <span className="flex-1">{job?.message || "Starting…"} {draft.status === "writing" && "· a full pack takes 1–4 minutes. You can leave this page; it carries on."}</span>
          {jobId && <Button variant="ghost" size="sm" onClick={cancel}><Square /> Stop</Button>}
        </div>
      </div>
    )
  }

  // questions to answer
  if (draft && draft.status === "questions") {
    return (
      <div className="space-y-4 rounded-xl border p-4">
        <div className="flex items-center gap-2 font-medium"><MessageCircleQuestion className="size-5 text-primary" /> A few questions before Claude writes</div>
        {draft.questions.map((q, i) => (
          <QuestionField key={q.id} n={i + 1} q={q} value={answers[q.id]} customValue={custom[q.id] ?? ""}
            onChange={(v) => setAnswers({ ...answers, [q.id]: v })} onCustom={(v) => setCustom({ ...custom, [q.id]: v })} />
        ))}
        <div className="space-y-1.5">
          <div className="text-sm font-medium">Anything else?</div>
          <Textarea className="min-h-16" value={(answers._notes as string) ?? ""} onChange={(e) => setAnswers({ ...answers, _notes: e.target.value })}
            placeholder="Optional: a scene you want, a joke to land, what to avoid…" />
        </div>
        <div className="flex flex-wrap items-center gap-2 border-t pt-3">
          <Button onClick={() => write()} disabled={busy}>{busy ? <Loader2 className="animate-spin" /> : <Wand2 />} Write the script</Button>
          <Button variant="ghost" onClick={() => write(true)} disabled={busy}>Skip, Claude decides</Button>
          <span className="flex-1" />
          <Button variant="ghost" size="sm" onClick={askAgain}><RotateCcw /> Different questions</Button>
          <Button variant="ghost" size="sm" onClick={reset}>Start over</Button>
        </div>
        <p className="text-xs text-muted-foreground">Questions you leave empty are Claude's call. Your answers are saved, so you can come back to this page later.</p>
      </div>
    )
  }

  return (
    <div className="space-y-3">
      {draft?.status === "failed" && (
        <div className="space-y-2 rounded-xl border border-destructive/40 bg-destructive/5 p-3 text-sm">
          <p className="font-medium text-destructive">Claude couldn't finish</p>
          <p className="whitespace-pre-wrap break-words text-muted-foreground">{draft.error}</p>
          <div className="flex flex-wrap gap-2">
            {draft.questions.length > 0
              ? <Button size="sm" onClick={() => write(draft.skipped)} disabled={busy}><RotateCcw /> Try writing again</Button>
              : <Button size="sm" onClick={askAgain} disabled={busy}><RotateCcw /> Try again</Button>}
            <Button size="sm" variant="ghost" onClick={reset}>Start over</Button>
          </div>
        </div>
      )}
      {draft?.status !== "failed" && (
        <div className="flex flex-wrap items-center gap-2">
          <Button onClick={() => start(false)} disabled={busy || !ready}>
            {busy ? <Loader2 className="animate-spin" /> : <Sparkles />} {startLabel ?? "Ask me questions, then write"}
          </Button>
          <Button variant="outline" onClick={() => start(true)} disabled={busy || !ready}>Skip questions, write now</Button>
          <span className="text-xs text-muted-foreground">
            {ready ? <>Uses your Claude subscription · {MODEL_NAMES[st.model] ?? st.model} <span className="opacity-70">(change in Settings)</span></> : notReadyText}
          </span>
        </div>
      )}
    </div>
  )
}

function QuestionField({ n, q, value, customValue, onChange, onCustom }: {
  n: number; q: ScriptQuestion; value: string | string[] | undefined; customValue: string
  onChange: (v: string | string[]) => void; onCustom: (v: string) => void
}) {
  const picked = Array.isArray(value) ? value : value ? [value] : []
  const toggle = (o: string) => {
    if (q.multi) onChange(picked.includes(o) ? picked.filter((x) => x !== o) : [...picked, o])
    else onChange(picked[0] === o ? "" : o)
  }
  return (
    <div className="space-y-1.5">
      <div className="text-sm"><span className="font-medium">{n}. {q.question}</span>{q.multi && <span className="text-muted-foreground"> · pick any</span>}</div>
      {q.why && <p className="text-xs text-muted-foreground">{q.why}</p>}
      <div className="flex flex-wrap gap-1.5">
        {q.options.map((o) => (
          <button key={o} type="button" onClick={() => toggle(o)}
            className={cn("flex items-center gap-1 rounded-full border px-3 py-1 text-sm transition-colors hover:bg-accent",
              picked.includes(o) && "border-primary bg-primary/10 text-foreground ring-1 ring-primary")}>
            {picked.includes(o) && <Check className="size-3.5" />}{o}
          </button>
        ))}
      </div>
      {q.allow_custom && (
        <Input className="h-8 max-w-md text-sm" value={customValue} onChange={(e) => onCustom(e.target.value)} placeholder="Or your own answer…" />
      )}
    </div>
  )
}
