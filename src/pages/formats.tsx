import { Link } from "react-router-dom"
import { FolderOpen, WandSparkles } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { PageHeader } from "@/components/layout/app-layout"
import { api, useApi } from "@/lib/api"
import { createHref, isRenderable, MUSIC, NICHES, VOICES, type Niche } from "@/lib/presets"
import { cn } from "@/lib/utils"

/** How a video in each renderable format gets made, in order. */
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

export function FormatsPage() {
  const channels = useApi(() => api.channels(), [])
  const projects = useApi(() => api.overviewProjects(), [])

  const channelCount = (n: Niche) => channels.data?.filter((c) => c.niche_id === n.id).length ?? 0
  const projectCount = (n: Niche) => projects.data?.filter((p) => p.format === n.id).length ?? 0

  const card = (n: Niche) => {
    const renderable = isRenderable(n)
    const projects = projectCount(n)
    const used = channelCount(n)
    return (
      <Card key={n.id} className="row-span-4 grid grid-rows-subgrid overflow-hidden pt-0">
        <div className={cn("flex h-20 items-end bg-gradient-to-br p-4 text-white", n.gradient)}>
          <n.icon className="size-7" />
        </div>
        <CardHeader className="content-start">
          <CardTitle className="flex items-center gap-2">
            {n.name}
            {n.planned && <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-medium uppercase text-amber-600 dark:text-amber-300">Planned</span>}
          </CardTitle>
          <CardDescription>{n.description}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-1 flex-col gap-3 text-sm">
          {STEPS[n.id] ? (
            <ol className="list-inside list-decimal space-y-0.5 text-muted-foreground">
              {STEPS[n.id].map((s) => <li key={s}>{s}</li>)}
            </ol>
          ) : (
            <>
              <div className="text-muted-foreground">
                Voice: {VOICES.find((v) => v.id === n.defaultVoiceId)?.name} · Music: {MUSIC.find((m) => m.id === n.defaultMusicId)?.name}
              </div>
              <p className="italic">“{n.hooks[0]}”</p>
            </>
          )}
          <div className="mt-auto text-xs text-muted-foreground">
            {projects} project{projects === 1 ? "" : "s"} · {used ? `${used} channel${used === 1 ? "" : "s"}` : "no channel yet"}
          </div>
        </CardContent>
        <CardFooter className="gap-2">
          <Button asChild className="flex-1" variant={renderable || n.planned ? "default" : "secondary"}>
            <Link to={createHref(n)}><WandSparkles /> {n.kind === "explainer" ? "New explainer" : n.kind === "music-mix" ? "New mix" : n.kind === "cinematic" ? "New story" : "New video"}</Link>
          </Button>
          {renderable && (
            <Button asChild variant="outline">
              <Link to={`/videos?format=${n.id}`}><FolderOpen /> Projects</Link>
            </Button>
          )}
        </CardFooter>
      </Card>
    )
  }

  return (
    <>
      <PageHeader
        title="Video formats"
        description="What kind of video gets made. Each channel picks one format; its image style and defaults are set on the channel."
      />
      <section className="space-y-3">
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{NICHES.map(card)}</div>
      </section>
    </>
  )
}
