import { useEffect, useState } from "react"
import { Loader2, RotateCcw, Settings2 } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { VoicePicker } from "@/components/cinematic/audio"
import { api, type ExplainerProject } from "@/lib/api"
import { PITCHES, RATES } from "@/lib/cinematic"

type V = { voice: string; rate: string; pitch: string }
const LANG_NAME: Record<string, string> = { en: "English", id: "Indonesian" }
const ALL_RATES = ["-20%", "-15%", "-10%", "-5%", "+0%", "+2%", "+4%", "+5%", "+8%", "+10%", "+15%"]

/** The channel's narrator per language: voice, speed and pitch, picked by ear. Saved on the channel. */
export function VoiceSettingsButton({ p, disabled, onSaved }: { p: ExplainerProject; disabled?: boolean; onSaved: () => void }) {
  const [open, setOpen] = useState(false)
  const langs = p.langs.length ? p.langs : ["en"]
  const [lang, setLang] = useState(langs[0])
  const [vals, setVals] = useState<Record<string, V>>({})
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (open) setVals(Object.fromEntries(langs.map((l) => [l, { voice: "", rate: "+0%", pitch: "+0Hz", ...(p.voices?.[l] ?? {}) }])))
  }, [open]) // eslint-disable-line react-hooks/exhaustive-deps

  const v = vals[lang] ?? { voice: "", rate: "+0%", pitch: "+0Hz" }
  const set = (patch: Partial<V>) => setVals({ ...vals, [lang]: { ...v, ...patch } })
  // a real line from this video, so the preview sounds like the video will
  const sample = p.blocks.flatMap((b) => b.beats).map((b) => (lang === "id" ? b.say_id : b.say)).find((s) => s && s.length > 20) ?? undefined
  const changed = langs.filter((l) => {
    const a = vals[l], b = p.voices?.[l]
    return a && (!b || a.voice !== b.voice || a.rate !== b.rate || a.pitch !== b.pitch)
  })

  const save = async () => {
    if (!p.channel_id) return
    setBusy(true)
    try {
      for (const l of changed) await api.setExplainerVoice(p.channel_id, { lang: l, ...vals[l] })
      toast.success("Voice saved for this channel. Press Make again to hear it in the video", { duration: 8000 })
      setOpen(false)
      onSaved()
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const reset = async () => {
    if (!p.channel_id) return
    setBusy(true)
    try {
      for (const l of langs) await api.setExplainerVoice(p.channel_id, { lang: l, reset: true })
      toast.success("Back to the look's voice. Press Make again to hear it in the video")
      setOpen(false)
      onSaved()
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <Button size="sm" variant="outline" disabled={disabled || !p.channel_id} title={p.channel_id ? undefined : "Pick a channel first (top right)"}
        onClick={() => setOpen(true)}><Settings2 /> Voice settings</Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-3xl">
          <DialogHeader>
            <DialogTitle>Voice settings</DialogTitle>
            <DialogDescription>
              The narrator for this channel's explainers, per language. Press play to hear a line from this video. Free Microsoft voices.
            </DialogDescription>
          </DialogHeader>
          {langs.length > 1 && (
            <div className="flex gap-1">
              {langs.map((l) => <Button key={l} size="sm" variant={lang === l ? "default" : "outline"} onClick={() => setLang(l)}>{LANG_NAME[l] ?? l.toUpperCase()}</Button>)}
            </div>
          )}
          <VoicePicker value={v.voice} rate={v.rate} pitch={v.pitch} sample={sample} onChange={(id) => set({ voice: id })}
            only={(id) => id.startsWith(lang === "id" ? "id-" : "en-")} />
          <div className="flex flex-wrap gap-4">
            <div className="w-40 space-y-1.5">
              <Label>Speed</Label>
              <Select value={v.rate} onValueChange={(rate) => set({ rate })}>
                <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>{[...new Set([...ALL_RATES, ...RATES, v.rate])].sort((a, b) => parseInt(a) - parseInt(b)).map((r) => <SelectItem key={r} value={r}>{r === "+0%" ? "Normal" : r}</SelectItem>)}</SelectContent>
              </Select>
            </div>
            <div className="w-40 space-y-1.5">
              <Label>Pitch</Label>
              <Select value={v.pitch} onValueChange={(pitch) => set({ pitch })}>
                <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>{[...new Set([...PITCHES, v.pitch])].sort((a, b) => parseInt(a) - parseInt(b)).map((x) => <SelectItem key={x} value={x}>{x === "+0Hz" ? "Normal" : x}</SelectItem>)}</SelectContent>
              </Select>
            </div>
            <p className="self-end pb-2 text-xs text-muted-foreground">Calm “explained simply” videos sit around 150–175 words a minute.</p>
          </div>
          <DialogFooter className="items-center gap-2 sm:justify-between">
            {p.voice_custom ? <Button variant="ghost" onClick={reset} disabled={busy}><RotateCcw /> Back to the look's voice</Button> : <span />}
            <div className="flex gap-2">
              <Button variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
              <Button onClick={save} disabled={busy || changed.length === 0}>{busy && <Loader2 className="animate-spin" />} Save</Button>
            </div>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
