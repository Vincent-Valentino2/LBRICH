import { cn } from "@/lib/utils"
import { MOODS } from "@/lib/lofi"
import { LofiScene } from "@/components/lofi/lofi-scene"
import { SampleButton } from "@/components/lofi/sample-button"

export function MoodPicker({ value, onPick, preferred = [] }: { value?: string; onPick: (id: string) => void; preferred?: string[] }) {
  const ordered = [...MOODS].sort((a, b) => Number(preferred.includes(b.id)) - Number(preferred.includes(a.id)))
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {ordered.map((m) => (
        <div
          key={m.id}
          className={cn(
            "group relative overflow-hidden rounded-[calc(var(--radius)*1.4)] border bg-card text-left transition-all hover:-translate-y-0.5 hover:shadow-md",
            value === m.id && "border-primary ring-2 ring-primary",
          )}
        >
          <button type="button" onClick={() => onPick(m.id)} className="block w-full text-left">
            <LofiScene compact moodId={m.id} sceneId={m.defaultScene} animation={m.defaultAnimation} visualizer="none" className="rounded-none" />
            <div className="p-3 pr-12">
              <div className="flex items-center gap-1.5 font-medium">
                {m.emoji} {m.name}
                {preferred.includes(m.id) && <span className="rounded-full bg-primary/15 px-1.5 text-[10px] text-primary">channel</span>}
              </div>
              <div className="text-xs text-muted-foreground">{m.tagline}</div>
              <div className="mt-2 text-[11px] text-muted-foreground">
                {m.bpm[0]}–{m.bpm[1]} BPM · {m.instruments.join(", ")}
              </div>
            </div>
          </button>
          <SampleButton
            moodId={m.id}
            bpm={Math.round((m.bpm[0] + m.bpm[1]) / 2)}
            seed={`mood-${m.id}`}
            label={m.name}
            className="absolute right-3 bottom-3 size-9"
          />
        </div>
      ))}
    </div>
  )
}
