import type { ContentStatus } from "@/lib/api"

export const CONTENT_STATUS: Record<ContentStatus, { label: string; className: string }> = {
  draft: { label: "Draft", className: "bg-slate-500/15 text-slate-600 dark:text-slate-300" },
  ready: { label: "Ready", className: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-300" },
  scheduled: { label: "Scheduled", className: "bg-indigo-500/15 text-indigo-600 dark:text-indigo-300" },
  published: { label: "Published", className: "bg-green-600/15 text-green-700 dark:text-green-300" },
  archived: { label: "Archived", className: "bg-zinc-500/15 text-zinc-500" },
}

export const STATUS_ORDER: ContentStatus[] = ["draft", "ready", "scheduled", "published", "archived"]

export const fmtBytes = (b: number) =>
  b >= 1e9 ? `${(b / 1e9).toFixed(2)} GB` : b >= 1e6 ? `${Math.round(b / 1e6)} MB` : `${Math.round(b / 1e3)} KB`

export const fmtLength = (sec: number) => {
  const s = Math.round(sec)
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const x = s % 60
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(x).padStart(2, "0")}` : `${m}:${String(x).padStart(2, "0")}`
}

export const toLocalInput = (iso: string) => {
  const d = new Date(iso)
  const p = (n: number) => String(n).padStart(2, "0")
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`
}
