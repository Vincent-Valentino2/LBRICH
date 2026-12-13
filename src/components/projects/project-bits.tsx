import { useState } from "react"
import { Link } from "react-router-dom"
import { ArrowRight, Film } from "lucide-react"
import { Card } from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import type { Channel, OverviewProject, ProjectFormat, ProjectStage } from "@/lib/api"
import { nicheById } from "@/lib/presets"
import { cn } from "@/lib/utils"
import { ProjectMenu } from "./project-bin"
import { ContentSheet } from "@/components/content/content-sheet"

export const FORMAT_LABEL: Record<ProjectFormat, string> = { explainer: "Explainer", cinematic: "Cinematic", lofi: "Lo-Fi" }

export const STAGES: { id: ProjectStage; label: string; className: string }[] = [
  { id: "writing", label: "Writing", className: "bg-slate-500/15 text-slate-700 dark:text-slate-300" },
  { id: "pictures", label: "Pictures", className: "bg-sky-500/15 text-sky-700 dark:text-sky-300" },
  { id: "making", label: "Making", className: "bg-violet-500/15 text-violet-700 dark:text-violet-300" },
  { id: "ready", label: "Ready to render", className: "bg-amber-500/15 text-amber-700 dark:text-amber-300" },
  { id: "finished", label: "Finished", className: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300" },
]
export const stageMeta = (s: ProjectStage) => STAGES.find((x) => x.id === s)!

export function outputsLabel(o: OverviewProject["outputs"]) {
  const parts = [o.long ? `${o.long} long` : "", o.short ? `${o.short} short${o.short === 1 ? "" : "s"}` : ""].filter(Boolean)
  return parts.join(" · ")
}

/** A project with an editor opens it; a lo-fi mix (no editor) opens its video's details right here. */
function Open({ p, onOpen, className, children }: { p: OverviewProject; onOpen: () => void; className?: string; children: React.ReactNode }) {
  return p.open_content_id
    ? <button type="button" onClick={onOpen} className={cn("text-left", className)}>{children}</button>
    : <Link to={p.href} className={className}>{children}</Link>
}

/** A project of any format: cover, stage, next step, and a link to what it has made. */
export function ProjectCard({ p, channel, onChanged }: { p: OverviewProject; channel?: Channel; onChanged?: () => void }) {
  const niche = nicheById(p.format)
  const st = stageMeta(p.stage)
  const outs = outputsLabel(p.outputs)
  const [open, setOpen] = useState(false)
  return (
    <Card className="group h-full gap-0 overflow-hidden py-0">
      {p.open_content_id && <ContentSheet id={open ? p.open_content_id : null} onClose={() => setOpen(false)} onChanged={onChanged} />}
      <Open p={p} onOpen={() => setOpen(true)} className="relative block aspect-video w-full overflow-hidden bg-muted">
        {p.cover ? (
          <img src={p.cover} alt="" loading="lazy" className="size-full object-cover transition-transform group-hover:scale-[1.02]" />
        ) : (
          <div className={cn("flex size-full items-center justify-center bg-gradient-to-br text-white/80", niche.gradient)}>
            <niche.icon className="size-10" />
          </div>
        )}
        <span className="absolute left-2 top-2 inline-flex items-center gap-1 rounded bg-black/65 px-1.5 py-0.5 text-[11px] text-white backdrop-blur">
          <niche.icon className="size-3" /> {FORMAT_LABEL[p.format]}
        </span>
        <span className={cn("absolute right-2 top-2 rounded px-1.5 py-0.5 text-[11px] font-medium backdrop-blur", st.className, "bg-background/85")}>{st.label}</span>
      </Open>
      <div className="flex flex-1 flex-col gap-2 p-4">
        <div className="flex items-start gap-1">
          <Open p={p} onOpen={() => setOpen(true)} className="line-clamp-2 min-w-0 flex-1 font-semibold hover:underline">{p.title}</Open>
          {onChanged && <ProjectMenu format={p.format} id={p.id} title={p.title} onChanged={onChanged} className="-mt-1 -mr-2" />}
        </div>
        <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
          {channel ? <><span className="size-2 rounded-full" style={{ background: channel.color }} />{channel.name}</> : <span className="italic">No channel</span>}
          <span>·</span><span className="truncate">{p.meta}</span>
        </div>
        {p.stage !== "finished" && <Progress value={p.progress * 100} />}
        <div className="mt-auto flex items-center gap-2 pt-1 text-xs">
          <Open p={p} onOpen={() => setOpen(true)} className={cn("min-w-0 flex-1 truncate font-medium", p.stage === "finished" ? "text-emerald-600" : "text-primary")}>
            {p.stage === "finished" ? "" : "Next: "}{p.next}
          </Open>
          {outs && (
            <Link to={`/content?project=${encodeURIComponent(p.content_project_id)}`} title="See these videos in Finished videos" className="inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 text-muted-foreground hover:bg-accent hover:text-foreground">
              <Film className="size-3" /> {outs} <ArrowRight className="size-3" />
            </Link>
          )}
        </div>
      </div>
    </Card>
  )
}
