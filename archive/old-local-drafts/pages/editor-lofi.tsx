import { useEffect, useMemo, useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { ArrowLeft, Clapperboard, CloudUpload, Copy, Download, Headphones, Loader2, MoreHorizontal, Pause, Play, RefreshCw, SkipBack, Sparkles, Trash2 } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Progress } from "@/components/ui/progress"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import { StatusBadge } from "@/components/video/bits"
import { ScheduleDialog } from "@/components/video/schedule-dialog"
import { LofiScene } from "@/components/lofi/lofi-scene"
import { LibraryPanel } from "@/components/lofi/library-panel"
import { MoodPicker } from "@/components/lofi/mood-picker"
import { TracklistEditor } from "@/components/lofi/tracklist-editor"
import { VisualSettings } from "@/components/lofi/visual-settings"
import { ImagePanel } from "@/components/media/image-panel"
import { api, useApi, useJob, type Asset } from "@/lib/api"
import { ChannelPicker } from "@/components/channels/channel-picker"
import { generateDescription, generateTitle, generateTracklist, humanLength, mixDuration, moodById, SCENES, timestamp } from "@/lib/lofi"
import type { useStore } from "@/lib/store"
import { cn } from "@/lib/utils"
import type { MixSettings, VideoProject } from "@/types"

/** Preview speed: 1 real second advances the mix this many seconds. */
const PREVIEW_SPEED = 20

export function LofiEditor({
  video,
  dispatch,
}: {
  video: VideoProject & { mix: MixSettings }
  dispatch: ReturnType<typeof useStore>["dispatch"]
}) {
  const navigate = useNavigate()
  const { mix } = video
  const mood = moodById(mix.moodId)
  const patch = (p: Partial<VideoProject>) => dispatch({ type: "video/patch", id: video.id, patch: p })
  const patchMix = (p: Partial<MixSettings>) => patch({ mix: { ...mix, ...p } })

  const total = mixDuration(mix.tracks)
  const [time, setTime] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [showMoods, setShowMoods] = useState(false)
  const channels = useApi(() => api.channels(), [])
  const channel = channels.data?.find((c) => c.id === video.channelId) ?? null
  const [previewJobId, setPreviewJobId] = useState<string>()
  const [previewUrl, setPreviewUrl] = useState<string>()

  // Real render on the backend; resumes polling if you come back mid-render.
  const renderJobId = video.status === "rendering" ? mix.render?.jobId : undefined
  const renderJob = useJob(renderJobId, (j) => {
    if (j.status === "done") {
      const r = j.result as { video: Asset; thumbnail: Asset; audio: Asset; duration_sec: number; content_id?: string }
      patch({
        status: "ready",
        renderProgress: 100,
        mix: {
          ...mix,
          render: {
            jobId: j.id,
            videoUrl: r.video.url,
            thumbnailUrl: r.thumbnail.url,
            audioUrl: r.audio.url,
            durationSec: r.duration_sec,
            renderedAt: new Date().toISOString(),
            contentId: r.content_id,
          },
        },
      })
      toast.success("Mix rendered")
    } else {
      patch({ status: "editing", renderProgress: 0, mix: { ...mix, render: { jobId: j.id, error: j.message } } })
      toast.error(`Render failed: ${j.message}`)
    }
  })
  const renderPct = renderJob ? Math.round(renderJob.progress) : video.renderProgress

  const startRender = async () => {
    try {
      const job = await api.renderLofi(video.id, {
        title: video.title,
        mood_id: mix.moodId,
        tracks: mix.tracks.map(({ id, title, durationSec, bpm, libraryTrackId }) => ({ id, title, durationSec, bpm, libraryTrackId })),
        ambience_id: mix.ambienceId,
        ambience_volume: mix.ambienceVolume,
        animation: mix.animation,
        image_asset_id: mix.imageAssetId ?? null,
        scene_prompt: SCENES.find((s) => s.id === mix.sceneId)?.prompt ?? "",
        description: mix.description,
        tags: mix.tags,
        channel_id: video.channelId ?? null,
      })
      patch({ status: "rendering", renderProgress: 0, mix: { ...mix, render: { jobId: job.id } } })
      toast("Rendering started")
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  useJob(previewJobId, (j) => {
    setPreviewJobId(undefined)
    if (j.status === "done") setPreviewUrl((j.result as { audio: Asset }).audio.url)
    else toast.error(j.message || "Preview failed")
  })
  const hearSample = async () => {
    const t = mix.tracks[activeIndex] ?? mix.tracks[0]
    try {
      const job = await api.previewLofi(video.id, { mood_id: mix.moodId, bpm: t?.bpm ?? 75, seconds: 30, title: t?.title ?? "Preview" })
      setPreviewUrl(undefined)
      setPreviewJobId(job.id)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  useEffect(() => {
    if (!playing) return
    const t = setInterval(() => {
      setTime((cur) => {
        const next = cur + PREVIEW_SPEED / 10
        if (next >= total) {
          setPlaying(false)
          return total
        }
        return next
      })
    }, 100)
    return () => clearInterval(t)
  }, [playing, total])

  const starts = useMemo(() => {
    let acc = 0
    return mix.tracks.map((t) => {
      const s = acc
      acc += t.durationSec
      return s
    })
  }, [mix.tracks])
  const activeIndex = Math.max(0, starts.findLastIndex((s) => s <= time))
  const activeTrack = mix.tracks[activeIndex]

  const isLocked = video.status === "rendering" || video.status === "published"
  const rendered = video.renderProgress >= 100 && (video.status === "ready" || video.status === "scheduled")

  const refreshDescription = () => patchMix({ description: generateDescription(mix.moodId, mix.tracks) })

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
            className="h-auto border-0 bg-transparent px-0 text-xl font-semibold shadow-none focus-visible:ring-0 dark:bg-transparent"
            aria-label="Title"
          />
          <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <StatusBadge status={video.status} /> {mood.emoji} {mood.name} Lo-Fi · 16:9 YouTube · {humanLength(total)} · {mix.tracks.length} tracks
            {video.scheduledAt && video.status === "scheduled" && (
              <> · {new Date(video.scheduledAt).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}</>
            )}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <ChannelPicker
            channels={channels.data?.filter((c) => c.niche_id === "lofi") ?? null}
            value={video.channelId}
            onChange={(c) => patch({ channelId: c?.id })}
            className="w-56"
            disabled={isLocked}
          />
          <Button
            variant="outline"
            disabled={isLocked || mix.tracks.length === 0}
            onClick={startRender}
          >
            <Clapperboard /> {video.renderProgress >= 100 ? "Re-render" : "Render"}
          </Button>
          <ScheduleDialog
            initial={video.scheduledAt}
            disabled={video.status === "published"}
            onSchedule={(iso) => {
              patch({ scheduledAt: iso, status: rendered ? "scheduled" : video.status })
              toast.success(rendered ? "Scheduled" : "Date saved — render the mix to lock it in")
            }}
          />
          <Button disabled={!rendered} asChild={rendered}>
            {rendered ? (
              <Link to="/content"><CloudUpload /> Publish from Content</Link>
            ) : (
              <span><CloudUpload /> Publish from Content</span>
            )}
          </Button>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="icon" aria-label="More"><MoreHorizontal /></Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem
                variant="destructive"
                onClick={() => {
                  dispatch({ type: "video/delete", id: video.id })
                  toast("Mix deleted")
                  navigate("/videos")
                }}
              >
                <Trash2 /> Delete mix
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>

      {video.status === "rendering" && (
        <div className="mb-4 space-y-1">
          <div className="flex justify-between text-xs text-muted-foreground">
            <span>{renderJob?.message || `Rendering ${humanLength(total)} mix…`}</span>
            <span className="tabular-nums">{renderPct}%</span>
          </div>
          <Progress value={renderPct} />
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_440px]">
        <div className="space-y-4">
          <LofiScene
            moodId={mix.moodId}
            sceneId={mix.sceneId}
            animation={mix.animation}
            visualizer={mix.visualizer}
            showClock={mix.showClock}
            title={video.title}
            nowPlaying={activeTrack?.title}
            paused={!playing}
            imageUrl={mix.imageUrl}
            className="shadow-sm"
          />

          <Card className="gap-3 py-4">
            <CardContent className="space-y-3 px-4">
              <div className="flex items-center gap-2">
                <Button size="icon" variant="ghost" aria-label="Restart" onClick={() => setTime(0)}>
                  <SkipBack />
                </Button>
                <Button
                  size="icon"
                  aria-label={playing ? "Pause" : "Play"}
                  disabled={total === 0}
                  onClick={() => {
                    if (time >= total) setTime(0)
                    setPlaying((p) => !p)
                  }}
                >
                  {playing ? <Pause /> : <Play />}
                </Button>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm font-medium">{activeTrack?.title ?? "—"}</div>
                  <div className="text-xs text-muted-foreground tabular-nums">
                    {timestamp(time)} / {timestamp(total)} · preview runs at {PREVIEW_SPEED}×
                  </div>
                </div>
              </div>
              {/* Track timeline */}
              <div
                className="relative flex h-10 w-full cursor-pointer overflow-hidden rounded-xl border"
                onClick={(e) => {
                  const r = e.currentTarget.getBoundingClientRect()
                  setTime(((e.clientX - r.left) / r.width) * total)
                }}
              >
                {mix.tracks.map((t, i) => (
                  <div
                    key={t.id}
                    title={`${timestamp(starts[i])} ${t.title}`}
                    style={{ flexGrow: t.durationSec, background: mood.colors[i % 2 === 0 ? 1 : 0] }}
                    className={cn("min-w-0 border-r border-black/20 last:border-r-0", i === activeIndex ? "opacity-100" : "opacity-55")}
                  />
                ))}
                {total > 0 && (
                  <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-white shadow" style={{ left: `${(time / total) * 100}%` }} />
                )}
              </div>
              <div className="flex items-center gap-2 text-[11px] text-muted-foreground">
                <span className="w-16 shrink-0">Ambience</span>
                <div className="h-1.5 flex-1 rounded-full bg-muted">
                  <div className="h-1.5 rounded-full bg-chart-2" style={{ width: mix.ambienceId === "none" ? 0 : `${mix.ambienceVolume}%` }} />
                </div>
              </div>
            </CardContent>
          </Card>

          {mix.render?.videoUrl && video.status !== "rendering" && (
            <Card className="gap-3 py-4">
              <CardHeader className="px-4">
                <CardTitle className="flex items-center justify-between text-base">
                  Rendered video
                  <span className="text-xs font-normal text-muted-foreground">
                    {humanLength(mix.render.durationSec ?? 0)} · 1080p
                    {mix.render.renderedAt && ` · ${new Date(mix.render.renderedAt).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}`}
                  </span>
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 px-4">
                <video src={mix.render.videoUrl} poster={mix.render.thumbnailUrl} controls preload="metadata" className="w-full rounded-xl bg-black" />
                <div className="flex flex-wrap gap-2">
                  <Button variant="outline" size="sm" asChild>
                    <a href={mix.render.videoUrl} download><Download /> Video (.mp4)</a>
                  </Button>
                  <Button variant="outline" size="sm" asChild>
                    <a href={mix.render.audioUrl} download><Download /> Audio (.m4a)</a>
                  </Button>
                  <Button variant="outline" size="sm" asChild>
                    <a href={mix.render.thumbnailUrl} download><Download /> Thumbnail</a>
                  </Button>
                  {mix.render.contentId && (
                    <Button size="sm" asChild>
                      <Link to={`/content?open=${mix.render.contentId}`}>Open in Content</Link>
                    </Button>
                  )}
                </div>
              </CardContent>
            </Card>
          )}
          {mix.render?.error && video.status !== "rendering" && (
            <p className="rounded-xl border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive">Last render failed: {mix.render.error}</p>
          )}
        </div>

        <Tabs defaultValue="music">
          <TabsList className="w-full">
            <TabsTrigger value="music">Music</TabsTrigger>
            <TabsTrigger value="visual">Visual</TabsTrigger>
            <TabsTrigger value="youtube">YouTube</TabsTrigger>
          </TabsList>

          <TabsContent value="music" className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="outline" size="sm" onClick={() => setShowMoods((s) => !s)} disabled={isLocked}>
                {mood.emoji} {mood.name} · change mood
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={isLocked}
                onClick={() => patchMix({ tracks: generateTracklist(mix.moodId, Math.max(30, Math.round(total / 60))) })}
              >
                <RefreshCw /> Use synth tracks
              </Button>
              <Button variant="outline" size="sm" onClick={hearSample} disabled={!!previewJobId}>
                {previewJobId ? <Loader2 className="animate-spin" /> : <Headphones />} Hear a sample
              </Button>
            </div>
            {previewUrl && (
              <audio src={previewUrl} controls autoPlay className="w-full" />
            )}
            <LibraryPanel
              moodId={mix.moodId}
              minutes={Math.max(30, Math.round(total / 60 / 30) * 30)}
              disabled={isLocked}
              onFill={(tracks) => patchMix({ tracks })}
              onAdd={(t) => patchMix({ tracks: [...mix.tracks, t] })}
            />
            {showMoods && (
              <div className="max-h-[420px] overflow-auto rounded-xl border p-2 [&_.grid]:grid-cols-2 [&_.grid]:xl:grid-cols-2">
                <MoodPicker
                  value={mix.moodId}
                  onPick={(moodId) => {
                    const m = moodById(moodId)
                    patchMix({ moodId, sceneId: m.defaultScene, animation: m.defaultAnimation, ambienceId: m.defaultAmbience, tags: m.tags })
                    setShowMoods(false)
                    toast(`Mood set to ${m.name} — regenerate tracks to match`)
                  }}
                />
              </div>
            )}
            <TracklistEditor
              moodId={mix.moodId}
              tracks={mix.tracks}
              onChange={(tracks) => patchMix({ tracks })}
              activeIndex={activeIndex}
              onSelect={(i) => setTime(starts[i])}
              disabled={isLocked}
            />
          </TabsContent>

          <TabsContent value="visual" className="space-y-4">
            <Card>
              <CardHeader><CardTitle className="text-base">Background image</CardTitle></CardHeader>
              <CardContent>
                <ImagePanel
                  key={channel?.image_style_id ?? "default"}
                  defaultStyleId={channel?.image_style_id ?? undefined}
                  projectId={video.id}
                  defaultSubject={SCENES.find((s) => s.id === mix.sceneId)?.prompt ?? video.topic}
                  palette={mix.moodId}
                  selectedId={mix.imageAssetId}
                  disabled={isLocked}
                  onSelect={(a) => patchMix({ imageAssetId: a?.id, imageUrl: a?.url })}
                />
              </CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle className="text-base">Scene & sound</CardTitle></CardHeader>
              <CardContent>
                <fieldset disabled={isLocked}>
                  <VisualSettings mix={mix} onChange={patchMix} />
                </fieldset>
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="youtube">
            <Card>
              <CardHeader><CardTitle className="text-base">YouTube details</CardTitle></CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <Label>Title</Label>
                    <Button variant="ghost" size="xs" onClick={() => patch({ title: generateTitle(mix.moodId, total) })}>
                      <Sparkles /> New title
                    </Button>
                  </div>
                  <Input value={video.title} onChange={(e) => patch({ title: e.target.value })} maxLength={100} />
                </div>
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <Label>Description</Label>
                    <div className="flex gap-1">
                      <Button variant="ghost" size="xs" onClick={refreshDescription}>
                        <RefreshCw /> Sync timestamps
                      </Button>
                      <Button
                        variant="ghost"
                        size="xs"
                        onClick={() => {
                          navigator.clipboard?.writeText(mix.description)
                          toast("Description copied")
                        }}
                      >
                        <Copy /> Copy
                      </Button>
                    </div>
                  </div>
                  <Textarea value={mix.description} onChange={(e) => patchMix({ description: e.target.value })} className="min-h-72 font-mono text-xs" />
                </div>
                <div className="space-y-2">
                  <Label>Tags</Label>
                  <Input
                    value={mix.tags.join(", ")}
                    onChange={(e) => patchMix({ tags: e.target.value.split(",").map((t) => t.trim()).filter(Boolean) })}
                  />
                </div>
                <div className="space-y-2">
                  <div className="flex justify-between">
                    <Label>Thumbnail</Label>
                    <span className="text-xs text-muted-foreground">from the scene</span>
                  </div>
                  {mix.render?.thumbnailUrl ? (
                    <img src={mix.render.thumbnailUrl} alt="Thumbnail" className="w-full rounded-xl" />
                  ) : (
                    <LofiScene
                      moodId={mix.moodId}
                      sceneId={mix.sceneId}
                      animation="none"
                      visualizer="none"
                      title={video.title}
                      imageUrl={mix.imageUrl}
                      paused
                    />
                  )}
                </div>
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      </div>
    </>
  )
}
