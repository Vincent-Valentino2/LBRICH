import { Link } from "react-router-dom"
import { ArrowRight, FolderOpen, WandSparkles } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { PageHeader } from "@/components/layout/app-layout"
import { api, useApi } from "@/lib/api"
import { createHref, isRenderable, NICHES, type Niche } from "@/lib/presets"
import { cn } from "@/lib/utils"

/** What each format turns into, so the choice is about the output. */
const MAKES: Record<string, string[]> = {
  explainer: ["Long 16:9 video", "A short per item", "Thumbnail", "EN + ID"],
  lofi: ["1–3 hour mix", "Animated loop", "Tracklist", "Thumbnail"],
  cinematic: ["Long 16:9 film", "3 shorts", "Subtitles", "Thumbnail"],
}

/** How a video in each format gets made, in order. */
const STEPS: Record<string, string[]> = {
  explainer: ["Import a script (JSON)", "Flow draws a picture per beat", "Voice + render 16:9, shorts and thumbnail", "Finished files land in Finished videos"],
  lofi: ["Pick mood, theme, colour, picture and length", "Unused library songs + fresh Flow Music songs", "Flow draws the picture; loop, mix and thumbnail are made", "Finished video lands in Finished videos"],
  cinematic: [
    "Start a story: genre, point of view, narrator (or import a pack)",
    "Write it: cast, places, scenes with narration and shots",
    "Flow draws faces and keyframes; clips are made free, by Veo or uploaded",
    "Narration, sound, grade and subtitles → 16:9, shorts, thumbnail",
  ],
}

const startLabel = (n: Niche) => (n.kind === "explainer" ? "New explainer" : n.kind === "music-mix" ? "New mix" : n.kind === "cinematic" ? "New story" : "New video")

/** New video: every format in one place — what it makes, how it's made, and where its projects are. */
export function CreatePage() {
  const channels = useApi(() => api.channels(), [])
  const projects = useApi(() => api.overviewProjects(), [])

  return (
    <>
      <PageHeader
        title="New video"
        description="Pick a format. Each one starts in its own guided flow; unfinished work waits in Projects, rendered videos in Finished videos."
      />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {NICHES.map((n) => {
          const nProjects = projects.data?.filter((p) => p.format === n.id).length ?? 0
          const nChannels = channels.data?.filter((c) => c.niche_id === n.id).length ?? 0
          return (
            <Card key={n.id} className="group h-full gap-0 overflow-hidden py-0 transition-shadow hover:shadow-md">
              <Link to={createHref(n)} className={cn("flex h-24 items-end bg-gradient-to-br p-5 text-white", n.gradient)}>
                <n.icon className="size-9" />
              </Link>
              <div className="flex flex-1 flex-col gap-3 p-5">
                <div className="flex items-center gap-2 text-lg font-semibold">
                  {n.name}
                  {n.planned && <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-medium uppercase text-amber-600 dark:text-amber-300">Planned</span>}
                </div>
                <p className="text-sm text-muted-foreground">{n.description}</p>
                {MAKES[n.id] && (
                  <div className="flex flex-wrap gap-1.5">
                    {MAKES[n.id].map((m) => <span key={m} className="rounded-full bg-muted px-2 py-0.5 text-xs">{m}</span>)}
                  </div>
                )}
                {STEPS[n.id] && (
                  <ol className="list-inside list-decimal space-y-0.5 text-sm text-muted-foreground">
                    {STEPS[n.id].map((s) => <li key={s}>{s}</li>)}
                  </ol>
                )}
                <div className="mt-auto pt-1 text-xs text-muted-foreground">
                  {nProjects} project{nProjects === 1 ? "" : "s"} · {nChannels ? `${nChannels} channel${nChannels === 1 ? "" : "s"}` : "no channel yet"}
                </div>
                <div className="flex gap-2">
                  <Button asChild className="flex-1">
                    <Link to={createHref(n)}><WandSparkles /> {startLabel(n)} <ArrowRight className="transition-transform group-hover:translate-x-0.5" /></Link>
                  </Button>
                  {isRenderable(n) && nProjects > 0 && (
                    <Button asChild variant="outline"><Link to={`/videos?format=${n.id}`}><FolderOpen /> Projects</Link></Button>
                  )}
                </div>
              </div>
            </Card>
          )
        })}
      </div>
    </>
  )
}
