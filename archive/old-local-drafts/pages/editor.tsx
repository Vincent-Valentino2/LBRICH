import { useEffect, useMemo, useState } from "react"
import { Link, useNavigate, useParams } from "react-router-dom"
import { ArrowLeft, MoreHorizontal, Pause, Play, SkipBack, Trash2 } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { SceneList } from "@/components/video/scene-list"
import { ScheduleDialog } from "@/components/video/schedule-dialog"
import { StatusBadge, VideoFrame } from "@/components/video/bits"
import { CAPTION_STYLES, MUSIC, nicheById, PLATFORMS, VOICES } from "@/lib/presets"
import { formatDuration, totalDuration } from "@/lib/generator"
import { useStore } from "@/lib/store"
import { cn } from "@/lib/utils"
import { LofiEditor } from "@/pages/editor-lofi"
import type { AspectRatio, CaptionStyle, Platform, VideoProject } from "@/types"

export function EditorPage() {
  const { id } = useParams()
  const { state, dispatch } = useStore()
  const video = state.videos.find((v) => v.id === id)

  if (!video) {
    return (
      <div className="py-20 text-center">
        <p className="mb-4 text-muted-foreground">Video not found.</p>
        <Button asChild variant="outline">
          <Link to="/videos">Back to videos</Link>
        </Button>
      </div>
    )
  }
  if (video.kind === "music-mix" && video.mix) {
    return <LofiEditor key={video.id} video={{ ...video, mix: video.mix }} dispatch={dispatch} />
  }
  return <Editor key={video.id} video={video} dispatch={dispatch} />
}

function Editor({
  video,
  dispatch,
}: {
  video: VideoProject
  dispatch: ReturnType<typeof useStore>["dispatch"]
}) {
  const navigate = useNavigate()
  const patch = (p: Partial<VideoProject>) => dispatch({ type: "video/patch", id: video.id, patch: p })
  const niche = nicheById(video.nicheId)
  const duration = totalDuration(video.scenes)

  const [playing, setPlaying] = useState(false)
  const [time, setTime] = useState(0)

  useEffect(() => {
    if (!playing) return
    const t = setInterval(() => {
      setTime((cur) => {
        if (cur + 0.1 >= duration) {
          setPlaying(false)
          return duration
        }
        return cur + 0.1
      })
    }, 100)
    return () => clearInterval(t)
  }, [playing, duration])

  const { activeScene, sceneStarts } = useMemo(() => {
    let acc = 0
    const starts = video.scenes.map((s) => {
      const start = acc
      acc += s.durationSec
      return start
    })
    const idx = Math.max(0, starts.findLastIndex((s) => s <= time))
    return { activeScene: video.scenes[idx], sceneStarts: starts }
  }, [video.scenes, time])

  const seekToScene = (sceneId: string) => {
    const i = video.scenes.findIndex((s) => s.id === sceneId)
    if (i >= 0) setTime(sceneStarts[i])
  }

  const isLocked = video.status === "published"
  const rendered = video.renderProgress >= 100 && (video.status === "ready" || video.status === "scheduled")

  const togglePlatform = (p: Platform) =>
    patch({ platforms: video.platforms.includes(p) ? video.platforms.filter((x) => x !== p) : [...video.platforms, p] })

  return (
    <>
      <div className="mb-6 flex flex-wrap items-center gap-3">
        <Button variant="ghost" size="icon" asChild aria-label="Back">
          <Link to="/videos"><ArrowLeft /></Link>
        </Button>
        <div className="min-w-0 flex-1">
          <Input
            value={video.title}
            onChange={(e) => patch({ title: e.target.value })}
            className="h-auto border-0 px-0 text-xl font-semibold shadow-none focus-visible:ring-0"
            aria-label="Title"
          />
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <StatusBadge status={video.status} /> {niche.name} · {video.aspectRatio} · {formatDuration(duration)}
            {video.scheduledAt && video.status === "scheduled" && (
              <> · {new Date(video.scheduledAt).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}</>
            )}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <ScheduleDialog
            initial={video.scheduledAt}
            disabled={video.status === "published" || video.scenes.length === 0}
            onSchedule={(iso) => {
              patch({ scheduledAt: iso, status: rendered ? "scheduled" : video.status })
              toast.success(rendered ? "Scheduled" : "Date saved — render the video to lock it in")
            }}
          />
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="icon" aria-label="More"><MoreHorizontal /></Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem
                variant="destructive"
                onClick={() => {
                  dispatch({ type: "video/delete", id: video.id })
                  toast("Video deleted")
                  navigate("/videos")
                }}
              >
                <Trash2 /> Delete video
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div className="space-y-4">
          <div className="flex justify-center rounded-xl bg-muted/50 p-4">
            <VideoFrame
              nicheId={video.nicheId}
              aspectRatio={video.aspectRatio}
              caption={video.captionStyle === "none" ? undefined : activeScene?.narration || video.hook}
              className={video.aspectRatio === "9:16" ? "w-full max-w-[280px]" : "w-full max-w-3xl"}
            >
              {video.scenes.length === 0 && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-black/40 p-4 text-center text-sm text-white">
                  This video has no script yet — add scenes below.
                </div>
              )}
            </VideoFrame>
          </div>

          <Card className="gap-3 py-4">
            <CardContent className="space-y-3 px-4">
              <div className="flex items-center gap-2">
                <Button size="icon" variant="ghost" aria-label="Restart" onClick={() => setTime(0)}>
                  <SkipBack />
                </Button>
                <Button
                  size="icon"
                  aria-label={playing ? "Pause" : "Play"}
                  disabled={duration === 0}
                  onClick={() => {
                    if (time >= duration) setTime(0)
                    setPlaying((p) => !p)
                  }}
                >
                  {playing ? <Pause /> : <Play />}
                </Button>
                <span className="text-sm tabular-nums text-muted-foreground">
                  {formatDuration(time)} / {formatDuration(duration)}
                </span>
              </div>
              {/* Timeline */}
              <div
                className="relative flex h-12 w-full cursor-pointer overflow-hidden rounded-md border"
                onClick={(e) => {
                  const r = e.currentTarget.getBoundingClientRect()
                  setTime(((e.clientX - r.left) / r.width) * duration)
                }}
              >
                {video.scenes.map((s, i) => (
                  <div
                    key={s.id}
                    style={{ flexGrow: s.durationSec }}
                    className={cn(
                      "flex min-w-0 items-center border-r bg-gradient-to-br px-2 text-[11px] text-white/90 last:border-r-0",
                      niche.gradient,
                      activeScene?.id === s.id ? "opacity-100" : "opacity-60",
                    )}
                  >
                    <span className="truncate">{i + 1}. {s.narration}</span>
                  </div>
                ))}
                {duration > 0 && (
                  <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-white shadow" style={{ left: `${(time / duration) * 100}%` }} />
                )}
              </div>
              <div className="flex h-3 items-center gap-1 text-[10px] text-muted-foreground">
                <span className="w-12">Voice</span>
                <div className="h-1.5 flex-1 rounded bg-primary/40" />
              </div>
              <div className="flex h-3 items-center gap-1 text-[10px] text-muted-foreground">
                <span className="w-12">Music</span>
                <div className={cn("h-1.5 flex-1 rounded", video.musicId === "none" ? "bg-transparent" : "bg-chart-2/50")} />
              </div>
            </CardContent>
          </Card>
        </div>

        <Tabs defaultValue="script">
          <TabsList className="w-full">
            <TabsTrigger value="script">Script</TabsTrigger>
            <TabsTrigger value="style">Style</TabsTrigger>
            <TabsTrigger value="publish">Publish</TabsTrigger>
          </TabsList>
          <TabsContent value="script" className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="hook">Hook</Label>
              <Input id="hook" value={video.hook} onChange={(e) => patch({ hook: e.target.value })} disabled={isLocked} />
            </div>
            <fieldset disabled={isLocked} className="disabled:opacity-60">
              <SceneList
                scenes={video.scenes}
                onChange={(scenes) => patch({ scenes, status: video.status === "idea" ? "scripting" : video.status })}
                activeId={activeScene?.id}
                onSelect={seekToScene}
              />
            </fieldset>
          </TabsContent>
          <TabsContent value="style">
            <Card>
              <CardHeader><CardTitle className="text-base">Look & sound</CardTitle></CardHeader>
              <CardContent className="space-y-4">
                <Field label="Aspect ratio">
                  <Select value={video.aspectRatio} onValueChange={(v) => patch({ aspectRatio: v as AspectRatio })}>
                    <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="9:16">9:16 · TikTok / Shorts</SelectItem>
                      <SelectItem value="16:9">16:9 · YouTube</SelectItem>
                    </SelectContent>
                  </Select>
                </Field>
                <Field label="Voice">
                  <Select value={video.voiceId} onValueChange={(v) => patch({ voiceId: v })}>
                    <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      {VOICES.map((v) => <SelectItem key={v.id} value={v.id}>{v.name} · {v.tone}</SelectItem>)}
                    </SelectContent>
                  </Select>
                </Field>
                <Field label="Music">
                  <Select value={video.musicId} onValueChange={(v) => patch({ musicId: v })}>
                    <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      {MUSIC.map((m) => <SelectItem key={m.id} value={m.id}>{m.name}</SelectItem>)}
                    </SelectContent>
                  </Select>
                </Field>
                <Field label="Captions">
                  <Select value={video.captionStyle} onValueChange={(v) => patch({ captionStyle: v as CaptionStyle })}>
                    <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      {CAPTION_STYLES.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}
                    </SelectContent>
                  </Select>
                </Field>
              </CardContent>
            </Card>
          </TabsContent>
          <TabsContent value="publish">
            <Card>
              <CardHeader><CardTitle className="text-base">Destinations</CardTitle></CardHeader>
              <CardContent className="space-y-3">
                {(Object.keys(PLATFORMS) as Platform[]).map((p) => {
                  const tooLong = duration > PLATFORMS[p].maxSec
                  return (
                    <label key={p} className="flex items-center gap-3 rounded-md border p-3 text-sm">
                      <Checkbox checked={video.platforms.includes(p)} onCheckedChange={() => togglePlatform(p)} />
                      <div className="flex-1">
                        <div className="font-medium">{PLATFORMS[p].name}</div>
                        <div className="text-xs text-muted-foreground">
                          {PLATFORMS[p].aspect}
                          {PLATFORMS[p].aspect !== video.aspectRatio && " · aspect mismatch"}
                          {tooLong && " · too long"}
                        </div>
                      </div>
                    </label>
                  )
                })}
                <p className="text-xs text-muted-foreground">
                  Short-video rendering isn't wired to the backend yet. Manage channels under{" "}
                  <Link to="/channels" className="underline">Channels</Link>.
                </p>
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      </div>
    </>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="space-y-2">
      <Label>{label}</Label>
      {children}
    </div>
  )
}
