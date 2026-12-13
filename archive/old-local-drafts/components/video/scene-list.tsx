import { Plus, Trash2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { uid } from "@/lib/generator"
import { cn } from "@/lib/utils"
import type { Scene } from "@/types"

export function SceneList({
  scenes,
  onChange,
  activeId,
  onSelect,
}: {
  scenes: Scene[]
  onChange: (scenes: Scene[]) => void
  activeId?: string
  onSelect?: (id: string) => void
}) {
  const patch = (id: string, p: Partial<Scene>) => onChange(scenes.map((s) => (s.id === id ? { ...s, ...p } : s)))

  return (
    <div className="space-y-3">
      {scenes.map((s, i) => (
        <div
          key={s.id}
          onClick={() => onSelect?.(s.id)}
          className={cn(
            "rounded-lg border p-3 transition-colors",
            onSelect && "cursor-pointer",
            activeId === s.id && "border-primary ring-1 ring-primary",
          )}
        >
          <div className="mb-2 flex items-center gap-2">
            <span className="text-xs font-medium text-muted-foreground">Scene {i + 1}</span>
            <div className="flex-1" />
            <Input
              type="number"
              min={1}
              max={60}
              value={s.durationSec}
              onChange={(e) => patch(s.id, { durationSec: Math.max(1, Number(e.target.value) || 1) })}
              className="h-7 w-16 text-xs"
              aria-label="Duration in seconds"
            />
            <span className="text-xs text-muted-foreground">s</span>
            <Button
              variant="ghost"
              size="icon"
              className="size-7"
              aria-label="Delete scene"
              onClick={(e) => {
                e.stopPropagation()
                onChange(scenes.filter((x) => x.id !== s.id))
              }}
            >
              <Trash2 className="size-3.5" />
            </Button>
          </div>
          <Textarea
            value={s.narration}
            onChange={(e) => patch(s.id, { narration: e.target.value })}
            placeholder="Voiceover narration"
            className="min-h-14 text-sm"
          />
          <Input
            value={s.visualPrompt}
            onChange={(e) => patch(s.id, { visualPrompt: e.target.value })}
            placeholder="Visual / b-roll prompt"
            className="mt-2 text-xs"
          />
        </div>
      ))}
      <Button
        variant="outline"
        className="w-full"
        onClick={() => onChange([...scenes, { id: uid(), narration: "", visualPrompt: "", durationSec: 5 }])}
      >
        <Plus /> Add scene
      </Button>
    </div>
  )
}
