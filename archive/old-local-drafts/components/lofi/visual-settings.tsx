import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Slider } from "@/components/ui/slider"
import { Switch } from "@/components/ui/switch"
import { AMBIENCES, ANIMATIONS, SCENES, VISUALIZERS } from "@/lib/lofi"
import type { LoopAnimation, MixSettings, Visualizer } from "@/types"

export function VisualSettings({ mix, onChange }: { mix: MixSettings; onChange: (p: Partial<MixSettings>) => void }) {
  const scene = SCENES.find((s) => s.id === mix.sceneId)
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <div className="space-y-2 sm:col-span-2">
        <Label>Background scene</Label>
        <Select value={mix.sceneId} onValueChange={(sceneId) => onChange({ sceneId })}>
          <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent>
            {SCENES.map((s) => <SelectItem key={s.id} value={s.id}>{s.name}</SelectItem>)}
          </SelectContent>
        </Select>
        {scene && <p className="text-xs text-muted-foreground">Image prompt: {scene.prompt}</p>}
      </div>
      <div className="space-y-2">
        <Label>Loop animation</Label>
        <Select value={mix.animation} onValueChange={(v) => onChange({ animation: v as LoopAnimation })}>
          <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent>
            {ANIMATIONS.map((a) => <SelectItem key={a.id} value={a.id}>{a.name}</SelectItem>)}
          </SelectContent>
        </Select>
      </div>
      <div className="space-y-2">
        <Label>Audio visualizer</Label>
        <Select value={mix.visualizer} onValueChange={(v) => onChange({ visualizer: v as Visualizer })}>
          <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent>
            {VISUALIZERS.map((a) => <SelectItem key={a.id} value={a.id}>{a.name}</SelectItem>)}
          </SelectContent>
        </Select>
      </div>
      <div className="space-y-2">
        <Label>Ambience layer</Label>
        <Select value={mix.ambienceId} onValueChange={(ambienceId) => onChange({ ambienceId })}>
          <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent>
            {AMBIENCES.map((a) => <SelectItem key={a.id} value={a.id}>{a.name}</SelectItem>)}
          </SelectContent>
        </Select>
      </div>
      <div className="space-y-3">
        <div className="flex justify-between">
          <Label>Ambience volume</Label>
          <span className="text-xs text-muted-foreground tabular-nums">{mix.ambienceVolume}%</span>
        </div>
        <Slider
          min={0}
          max={100}
          step={5}
          value={[mix.ambienceVolume]}
          disabled={mix.ambienceId === "none"}
          onValueChange={([ambienceVolume]) => onChange({ ambienceVolume })}
        />
      </div>
      <label className="flex items-center justify-between gap-3 rounded-xl border p-3 text-sm sm:col-span-2">
        <span>
          <span className="font-medium">Show clock</span>
          <span className="block text-xs text-muted-foreground">A live clock in the corner — popular on study streams.</span>
        </span>
        <Switch checked={mix.showClock} onCheckedChange={(showClock) => onChange({ showClock })} />
      </label>
    </div>
  )
}
