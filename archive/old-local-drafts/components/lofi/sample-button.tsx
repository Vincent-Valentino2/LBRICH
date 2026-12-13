import { Loader2, Pause, Play } from "lucide-react"
import { api } from "@/lib/api"
import { toggleSample, useSamplePlayer } from "@/lib/sample-player"
import { cn } from "@/lib/utils"

export function SampleButton({
  moodId,
  bpm,
  seed,
  className,
  label,
  url,
}: {
  /** Play this audio instead of a generated sample. */
  url?: string
  moodId: string
  bpm: number
  seed: string
  className?: string
  label?: string
}) {
  const player = useSamplePlayer()
  const key = `${moodId}|${bpm}|${seed}`
  const active = player.key === key
  return (
    <button
      type="button"
      aria-label={active ? "Stop sample" : `Play sample${label ? `: ${label}` : ""}`}
      title={active ? "Stop" : url ? "Play song" : "Play a 30-second sample"}
      onClick={(e) => {
        e.stopPropagation()
        toggleSample(key, url ?? api.sampleUrl(moodId, bpm, seed))
      }}
      className={cn(
        "flex size-8 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground shadow-sm transition-transform hover:scale-105",
        className,
      )}
    >
      {active && player.loading ? <Loader2 className="size-4 animate-spin" /> : active ? <Pause className="size-4" /> : <Play className="size-4 translate-x-px fill-current" />}
    </button>
  )
}
