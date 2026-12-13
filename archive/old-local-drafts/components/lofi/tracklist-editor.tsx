import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { SampleButton } from "@/components/lofi/sample-button"
import { uid } from "@/lib/generator"
import { mixDuration, timestamp } from "@/lib/lofi"
import { cn } from "@/lib/utils"
import type { MixTrack } from "@/types"

const SOURCE_LABEL: Record<MixTrack["source"], string> = { ai: "Synth", library: "Flow Music", licensed: "Licensed" }

export function TracklistEditor({
  tracks,
  onChange,
  activeIndex,
  onSelect,
  disabled,
  moodId,
}: {
  moodId?: string
  tracks: MixTrack[]
  onChange: (t: MixTrack[]) => void
  activeIndex?: number
  onSelect?: (i: number) => void
  disabled?: boolean
}) {
  const patch = (id: string, p: Partial<MixTrack>) => onChange(tracks.map((t) => (t.id === id ? { ...t, ...p } : t)))
  const move = (i: number, dir: -1 | 1) => {
    const j = i + dir
    if (j < 0 || j >= tracks.length) return
    const next = [...tracks]
    ;[next[i], next[j]] = [next[j], next[i]]
    onChange(next)
  }

  let start = 0
  return (
    <fieldset disabled={disabled} className="space-y-1.5 disabled:opacity-60">
      <div className="grid grid-cols-[2rem_3.5rem_1fr_4rem_3rem_auto] gap-2 px-2 text-[11px] font-medium text-muted-foreground uppercase">
        <span />
        <span>Start</span>
        <span>Title</span>
        <span>Length</span>
        <span>BPM</span>
        <span className="w-[5.25rem]" />
      </div>
      {tracks.map((t, i) => {
        const at = start
        start += t.durationSec
        return (
          <div
            key={t.id}
            onClick={() => onSelect?.(i)}
            className={cn(
              "grid grid-cols-[2rem_3.5rem_1fr_4rem_3rem_auto] items-center gap-2 rounded-xl border bg-card px-2 py-1.5",
              onSelect && "cursor-pointer",
              activeIndex === i && "border-primary ring-1 ring-primary",
            )}
          >
            {t.audioUrl ? (
              <SampleButton moodId={moodId ?? ""} bpm={t.bpm} seed={t.id} url={t.audioUrl} label={t.title} className="size-7" />
            ) : moodId ? (
              <SampleButton moodId={moodId} bpm={t.bpm} seed={`${t.id}:${t.title}`} label={t.title} className="size-7" />
            ) : (
              <span />
            )}
            <span className="text-xs text-muted-foreground tabular-nums">{timestamp(at)}</span>
            <div className="flex min-w-0 items-center gap-2">
              <Input value={t.title} onChange={(e) => patch(t.id, { title: e.target.value })} className="h-8 text-sm" aria-label="Track title" />
              <span className="hidden shrink-0 rounded-full bg-secondary px-2 py-0.5 text-[10px] text-secondary-foreground sm:inline">
                {SOURCE_LABEL[t.source]}
              </span>
            </div>
            <Input
              value={timestamp(t.durationSec)}
              onChange={(e) => {
                const [m, s] = e.target.value.split(":").map(Number)
                if (!Number.isNaN(m)) patch(t.id, { durationSec: Math.max(10, m * 60 + (s || 0)) })
              }}
              className="h-8 text-xs tabular-nums"
              disabled={!!t.libraryTrackId}
              title={t.libraryTrackId ? "Real song — length is fixed" : undefined}
              aria-label="Track length"
            />
            <span className="text-xs text-muted-foreground tabular-nums">{t.libraryTrackId ? "—" : t.bpm}</span>
            <div className="flex">
              <Button variant="ghost" size="icon-sm" aria-label="Move up" onClick={(e) => (e.stopPropagation(), move(i, -1))}>
                <ArrowUp />
              </Button>
              <Button variant="ghost" size="icon-sm" aria-label="Move down" onClick={(e) => (e.stopPropagation(), move(i, 1))}>
                <ArrowDown />
              </Button>
              <Button variant="ghost" size="icon-sm" aria-label="Remove track" onClick={(e) => (e.stopPropagation(), onChange(tracks.filter((x) => x.id !== t.id)))}>
                <Trash2 />
              </Button>
            </div>
          </div>
        )
      })}
      <div className="flex items-center justify-between pt-1">
        <Button
          variant="outline"
          size="sm"
          onClick={() => onChange([...tracks, { id: uid(), title: "Untitled track", durationSec: 150, bpm: 75, source: "library" }])}
        >
          <Plus /> Add track
        </Button>
        <span className="text-xs text-muted-foreground">
          {tracks.length} tracks · {timestamp(mixDuration(tracks))}
        </span>
      </div>
    </fieldset>
  )
}
