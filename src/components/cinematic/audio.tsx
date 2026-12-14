import { useRef, useState } from "react"
import { Check, Loader2, Pause, Play } from "lucide-react"
import { toast } from "sonner"
import { api } from "@/lib/api"
import { NARRATORS } from "@/lib/cinematic"
import { cn } from "@/lib/utils"

/** One shared player, so starting a preview stops the last one. */
let current: HTMLAudioElement | null = null
function play(url: string, onEnd: () => void) {
  current?.pause()
  const a = new Audio(url)
  current = a
  a.onended = onEnd
  a.onpause = onEnd
  void a.play().catch(onEnd)
}
function stop() {
  current?.pause()
  current = null
}

/** Pick the narrator by ear: a grid of voices, each with a play button. */
export function VoicePicker({ value, rate = "+0%", pitch = "+0Hz", onChange, sample, only }: {
  value?: string; rate?: string; pitch?: string; onChange: (id: string) => void; sample?: string
  only?: (id: string) => boolean // show just some voices, e.g. one language
}) {
  const [playing, setPlaying] = useState<string | null>(null)
  const [loading, setLoading] = useState<string | null>(null)

  const preview = async (id: string) => {
    if (playing === id) return stop()
    setLoading(id)
    try {
      const r = await api.cinematicVoicePreview({ id, rate, pitch, text: sample })
      setPlaying(id)
      play(r.url, () => setPlaying((p) => (p === id ? null : p)))
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setLoading(null)
    }
  }

  return (
    <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
      {NARRATORS.filter((v) => !only || only(v.id)).map((v) => (
        <div
          key={v.id}
          role="button"
          tabIndex={0}
          onClick={() => onChange(v.id)}
          onKeyDown={(e) => e.key === "Enter" && onChange(v.id)}
          className={cn("flex cursor-pointer items-center gap-3 rounded-lg border p-2.5 text-left transition-colors hover:bg-accent",
            value === v.id && "border-primary bg-primary/5 ring-1 ring-primary")}
        >
          <button
            type="button"
            aria-label={`Play ${v.name}`}
            onClick={(e) => { e.stopPropagation(); void preview(v.id) }}
            className="flex size-8 shrink-0 items-center justify-center rounded-full bg-muted hover:bg-primary hover:text-primary-foreground"
          >
            {loading === v.id ? <Loader2 className="size-4 animate-spin" /> : playing === v.id ? <Pause className="size-4" /> : <Play className="size-4" />}
          </button>
          <div className="min-w-0 flex-1">
            <div className="text-sm font-medium">{v.name}</div>
            <div className="truncate text-xs text-muted-foreground">{v.tone}</div>
          </div>
          {value === v.id && <Check className="size-4 text-primary" />}
        </div>
      ))}
    </div>
  )
}

/** A sound name you can click to hear. */
export function SoundButton({ name, className }: { name: string; className?: string }) {
  const [on, setOn] = useState(false)
  const ref = useRef(name)
  ref.current = name
  return (
    <button
      type="button"
      aria-label={`Hear ${name}`}
      title="Hear it"
      onClick={(e) => {
        e.stopPropagation()
        if (on) return stop()
        setOn(true)
        play(`/api/cinematic/sfx/${name}`, () => setOn(false))
      }}
      className={cn("inline-flex size-6 shrink-0 items-center justify-center rounded-full text-muted-foreground hover:bg-muted hover:text-foreground", className)}
    >
      {on ? <Pause className="size-3" /> : <Play className="size-3" />}
    </button>
  )
}
