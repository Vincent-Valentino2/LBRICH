import { Link, useSearchParams } from "react-router-dom"
import { useState } from "react"
import { Loader2, Search, Trash2, WandSparkles } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { PageHeader } from "@/components/layout/app-layout"
import { FORMAT_LABEL, ProjectCard, STAGES } from "@/components/projects/project-bits"
import { ProjectBinDialog } from "@/components/projects/project-bin"
import { api, useApi, type ProjectFormat } from "@/lib/api"
import { createHref, nicheById } from "@/lib/presets"
import { cn } from "@/lib/utils"

const FORMATS: ProjectFormat[] = ["explainer", "cinematic", "lofi"]

/** Every project, whatever its format: what's being made, how far it is, and what it has produced. */
export function VideosPage() {
  const list = useApi(() => api.overviewProjects(), [])
  const [binOpen, setBinOpen] = useState(false)
  const channels = useApi(() => api.channels(), [])
  const [params, setParams] = useSearchParams()
  const format = params.get("format") ?? "all"
  const stage = params.get("stage") ?? "all"
  const channel = params.get("channel") ?? "all"
  const q = params.get("q") ?? ""

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (!value || value === "all") next.delete(key)
    else next.set(key, value)
    setParams(next, { replace: true })
  }

  const all = list.data ?? []
  const byFormat = all.filter((p) => format === "all" || p.format === format)
  const items = byFormat.filter((p) =>
    (stage === "all" || (stage === "active" ? p.stage !== "finished" : p.stage === stage)) &&
    (channel === "all" || (channel === "none" ? !p.channel_id : p.channel_id === channel)) &&
    p.title.toLowerCase().includes(q.toLowerCase()))
  const newHref = format !== "all" ? createHref(nicheById(format)) : "/create"

  const chip = (active: boolean, onClick: () => void, label: React.ReactNode, count?: number, key?: string) => (
    <button key={key} type="button" onClick={onClick} aria-pressed={active}
      className={cn("rounded-full border px-3 py-1 text-sm transition-colors", active ? "border-primary bg-primary text-primary-foreground" : "hover:bg-accent")}>
      {label}{count ? <span className="ml-1.5 opacity-70">{count}</span> : null}
    </button>
  )

  return (
    <>
      <PageHeader
        title="Projects"
        description="Everything you're making, in every format. Finished projects keep their videos in Finished videos."
        actions={
          <>
            <Button variant="outline" onClick={() => setBinOpen(true)}><Trash2 /> Bin</Button>
            <Button asChild>
              <Link to={newHref}><WandSparkles /> {format !== "all" ? `New ${FORMAT_LABEL[format as ProjectFormat].toLowerCase()}` : "New video"}</Link>
            </Button>
          </>
        }
      />

      <div className="mb-3 flex flex-wrap gap-1.5">
        {chip(format === "all", () => set("format", "all"), "All formats", all.length)}
        {FORMATS.map((f) => {
          const N = nicheById(f)
          return chip(format === f, () => set("format", f), <span className="inline-flex items-center gap-1.5"><N.icon className="size-3.5" />{FORMAT_LABEL[f]}</span>,
            all.filter((p) => p.format === f).length, f)
        })}
      </div>

      <div className="mb-4 flex flex-col gap-2 lg:flex-row">
        <div className="flex flex-wrap gap-1.5">
          {chip(stage === "all", () => set("stage", "all"), "Any stage")}
          {chip(stage === "active", () => set("stage", "active"), "In progress", byFormat.filter((p) => p.stage !== "finished").length)}
          {STAGES.map((s) => {
            const n = byFormat.filter((p) => p.stage === s.id).length
            return n ? chip(stage === s.id, () => set("stage", s.id), s.label, n, s.id) : null
          })}
        </div>
        <div className="flex flex-1 gap-2 lg:justify-end">
          <div className="relative flex-1 lg:max-w-64">
            <Search className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input className="pl-8" placeholder="Search projects…" value={q} onChange={(e) => set("q", e.target.value)} />
          </div>
          <Select value={channel} onValueChange={(v) => set("channel", v)}>
            <SelectTrigger className="w-44"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All channels</SelectItem>
              <SelectItem value="none">No channel</SelectItem>
              {channels.data?.map((c) => (
                <SelectItem key={c.id} value={c.id}><span className="size-2 rounded-full" style={{ background: c.color }} /> {c.name}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      {list.error && <p className="mb-4 text-sm text-destructive">{list.error}</p>}
      {!list.data && !list.error && <Loader2 className="animate-spin text-muted-foreground" />}
      {list.data && items.length === 0 && (
        <Card className="items-center gap-3 p-10 text-center text-sm text-muted-foreground">
          {all.length === 0 ? "No projects yet." : "Nothing matches these filters."}
          <Button asChild><Link to={newHref}><WandSparkles /> Start a video</Link></Button>
        </Card>
      )}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
        {items.map((p) => <ProjectCard key={`${p.format}-${p.id}`} p={p} channel={channels.data?.find((c) => c.id === p.channel_id)} onChanged={list.refresh} />)}
      </div>
      <ProjectBinDialog open={binOpen} onOpenChange={setBinOpen} onChanged={list.refresh} />
    </>
  )
}
