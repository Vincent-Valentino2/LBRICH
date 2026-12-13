import { useEffect, useRef, useState } from "react"
import { Clock, Heart, ListPlus, Loader2, LogIn, Music2, Plus, Sparkles, Trash2, Upload, Wand } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Progress } from "@/components/ui/progress"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { api, useApi, useJob, type LibraryTrack } from "@/lib/api"
import { toMixTrack } from "@/lib/library-tracks"
import { moodById, timestamp } from "@/lib/lofi"
import { toggleSample, useSamplePlayer } from "@/lib/sample-player"
import { cn } from "@/lib/utils"
import type { MixTrack } from "@/types"

const SOURCE: Record<LibraryTrack["source"], string> = { flow_music: "Flow Music", upload: "Upload", synth: "Synth" }

/**
 * The mood's song library: generate with Flow Music, upload, audition,
 * and fill the mix's tracklist with real songs.
 */
export function LibraryPanel({
  moodId,
  minutes,
  onFill,
  onAdd,
  disabled,
}: {
  moodId: string
  minutes: number
  onFill: (tracks: MixTrack[]) => void
  onAdd: (track: MixTrack) => void
  disabled?: boolean
}) {
  const mood = moodById(moodId)
  const lib = useApi(() => api.libraryTracks(moodId), [moodId])
  const flow = useApi(() => api.flowStatus(), [])
  const [count, setCount] = useState("2")
  const [jobId, setJobId] = useState<string>()
  const fileRef = useRef<HTMLInputElement>(null)
  const player = useSamplePlayer()

  const job = useJob(jobId, (j) => {
    // (final refresh below)
    setJobId(undefined)
    lib.refresh()
    flow.refresh()
    if (j.status === "done") {
      const n = (j.result.tracks as unknown[] | undefined)?.length ?? 0
      if (j.result.stopped) toast.warning(j.message, { duration: 12000 })
      else toast.success(`${n} new ${mood.name} song${n === 1 ? "" : "s"} from Flow Music`)
    } else toast.error(j.message || "Flow Music generation failed", { duration: 8000 })
  })

  const jobProgressStep = job ? Math.floor(job.progress / 10) : -1
  useEffect(() => {
    if (jobProgressStep > 0) lib.refresh()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobProgressStep])

  const tracks = lib.data ?? []
  const totalSec = tracks.reduce((s, t) => s + t.duration_sec, 0)
  const targetMin = Math.min(180, Math.max(60, minutes))
  const missingSongs = Math.max(0, Math.ceil((targetMin * 60 - totalSec) / 160))
  const targetLabel = targetMin >= 60 ? `${targetMin / 60} hour${targetMin > 60 ? "s" : ""}` : `${targetMin} min`

  const generateUntil = async () => {
    try {
      const j = await api.libraryGenerateUntil({ mood_id: moodId, minutes: targetMin })
      setJobId(j.id)
      toast(`Generating ~${missingSongs} songs in batches of 4 — this takes a few minutes`)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  const generate = async () => {
    try {
      const j = await api.libraryGenerate({ mood_id: moodId, count: Number(count) })
      setJobId(j.id)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  const fill = async () => {
    try {
      const picked = await api.libraryFill(moodId, minutes)
      if (!picked.length) return toast("The library is empty for this mood — generate some songs first")
      onFill(picked.map(toMixTrack))
      const unique = new Set(picked.map((p) => p.id)).size
      if (unique < picked.length)
        toast.warning(`Only ${unique} songs in the library — they repeat to fill ${minutes} min. Generate more for variety.`, { duration: 8000 })
      else toast.success(`Filled ${picked.length} tracks from the library`)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  if (lib.error && !lib.data) {
    return <p className="rounded-xl border border-dashed p-3 text-sm text-muted-foreground">{lib.error}</p>
  }

  return (
    <fieldset disabled={disabled} className="space-y-3 rounded-xl border p-3 disabled:opacity-60">
      <div className="flex flex-wrap items-center gap-2">
        <Music2 className="size-4 text-primary" />
        <span className="font-medium">Track library</span>
        <span className="text-xs text-muted-foreground">
          {mood.emoji} {mood.name} · {tracks.length} songs · {timestamp(totalSec)}
        </span>
        <div className="flex-1" />
        <Button size="sm" onClick={fill} disabled={!tracks.length}>
          <Wand /> Fill {minutes >= 60 ? `${minutes / 60}h` : `${minutes}m`} mix
        </Button>
      </div>

      {missingSongs > 0 && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg bg-accent p-2.5 text-sm">
          <Clock className="size-4 shrink-0 text-accent-foreground" />
          <div className="min-w-0 flex-1">
            <div className="font-medium text-accent-foreground">
              {timestamp(totalSec)} of {targetLabel} — about {missingSongs} more song{missingSongs === 1 ? "" : "s"} for a mix with no repeats
            </div>
            <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-background">
              <div className="h-full rounded-full bg-primary" style={{ width: `${Math.min(100, (totalSec / (targetMin * 60)) * 100)}%` }} />
            </div>
          </div>
          <Button size="sm" onClick={generateUntil} disabled={!!jobId}>
            {jobId ? <Loader2 className="animate-spin" /> : <Sparkles />} Generate {targetLabel} of songs
          </Button>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" variant="outline" onClick={generate} disabled={!!jobId}>
          {jobId ? <Loader2 className="animate-spin" /> : <Sparkles />} Generate with Flow Music
        </Button>
        <Select value={count} onValueChange={setCount}>
          <SelectTrigger size="sm" className="w-20"><SelectValue /></SelectTrigger>
          <SelectContent>
            {["1", "2", "3", "4"].map((n) => <SelectItem key={n} value={n}>×{n}</SelectItem>)}
          </SelectContent>
        </Select>
        <Button size="sm" variant="outline" onClick={() => fileRef.current?.click()}>
          <Upload /> Upload
        </Button>
        <input
          ref={fileRef}
          type="file"
          accept="audio/*"
          hidden
          onChange={async (e) => {
            const f = e.target.files?.[0]
            e.target.value = ""
            if (!f) return
            try {
              await api.libraryUpload(moodId, f)
              lib.refresh()
              toast.success("Song added to the library")
            } catch (err) {
              toast.error((err as Error).message)
            }
          }}
        />
        {flow.data?.signin_window_open ? (
          <Button
            size="sm"
            variant="ghost"
            onClick={async () => {
              try {
                await api.flowSigninFinish()
                flow.refresh()
                toast.success("Signed in — Flow Music is ready")
              } catch (e) {
                toast.error((e as Error).message)
              }
            }}
          >
            <LogIn /> Done signing in
          </Button>
        ) : (
          <Button
            size="sm"
            variant="ghost"
            onClick={async () => {
              const r = await api.flowSignin("music")
              flow.refresh()
              toast(r.message, { duration: 10000 })
            }}
          >
            <LogIn /> Sign in to Flow Music
          </Button>
        )}
      </div>

      {job && job.status !== "done" && job.status !== "failed" && (
        <div className="space-y-1">
          <div className="flex justify-between text-xs text-muted-foreground">
            <span>{job.message || "Queued"}</span>
            <span className="tabular-nums">{Math.round(job.progress)}%</span>
          </div>
          <Progress value={job.progress} />
        </div>
      )}

      <div className="max-h-72 space-y-1 overflow-auto">
        {tracks.length === 0 && (
          <p className="py-3 text-center text-xs text-muted-foreground">
            No songs yet. Generate a few with Flow Music — they're saved and reused across mixes.
          </p>
        )}
        {tracks.map((t) => {
          const key = `lib:${t.id}`
          const active = player.key === key
          return (
            <div key={t.id} className="flex items-center gap-2 rounded-lg px-1.5 py-1 hover:bg-muted">
              <button
                type="button"
                aria-label={active ? "Stop" : `Play ${t.title}`}
                onClick={() => toggleSample(key, t.url)}
                className="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground"
              >
                {active && player.loading ? <Loader2 className="size-3.5 animate-spin" /> : active ? "❚❚" : "▶"}
              </button>
              <div className="min-w-0 flex-1">
                <div className="truncate text-sm">{t.title}</div>
                <div className="text-[11px] text-muted-foreground">
                  {SOURCE[t.source]} · {timestamp(t.duration_sec)} · used {t.uses}×
                </div>
              </div>
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label={t.favorite ? "Unfavourite" : "Favourite"}
                onClick={async () => {
                  await api.libraryUpdate(t.id, { favorite: !t.favorite })
                  lib.refresh()
                }}
              >
                <Heart className={cn(t.favorite && "fill-current text-pink-500")} />
              </Button>
              <Button variant="ghost" size="icon-sm" aria-label="Add to mix" onClick={() => onAdd(toMixTrack(t))}>
                <Plus />
              </Button>
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label="Delete song"
                onClick={async () => {
                  await api.libraryDelete(t.id)
                  lib.refresh()
                }}
              >
                <Trash2 />
              </Button>
            </div>
          )
        })}
      </div>
      {tracks.length > 0 && (
        <p className="flex items-center gap-1 text-[11px] text-muted-foreground">
          <ListPlus className="size-3" /> “Fill” picks favourites and least-used songs first, no repeats until the library runs out.
        </p>
      )}
    </fieldset>
  )
}
