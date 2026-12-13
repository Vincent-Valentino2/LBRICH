import { useEffect, useState } from "react"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Switch } from "@/components/ui/switch"
import { Textarea } from "@/components/ui/textarea"
import { api, useApi, type Channel, type ChannelInput, type PlatformId } from "@/lib/api"
import { AMBIENCES, ANIMATIONS, MOODS } from "@/lib/lofi"
import { NICHES } from "@/lib/presets"

export const PLATFORM_LABEL: Record<PlatformId, string> = {
  youtube: "YouTube",
  youtube_shorts: "YouTube Shorts",
  tiktok: "TikTok",
  instagram: "Instagram Reels",
  facebook: "Facebook",
}

const COLORS = ["#6c4df7", "#ff1476", "#00b8e6", "#2fd99a", "#f9a83f", "#e5484d", "#1d1f20"]

export const EMPTY_CHANNEL: ChannelInput = {
  platform: "youtube",
  name: "",
  niche_id: "lofi",
  color: COLORS[0],
  image_style_id: "lofi-anime",
  mood_ids: ["study"],
  visual: { animation: "dust", ambience_id: "vinyl", ambience_volume: 30 },
  title_template: "{title}",
  description_footer: "",
  default_tags: [],
  default_privacy: "public",
  notify_subscribers: true,
}

const TITLE_FIELDS = ["title", "mood", "length", "channel"]

/** Mirrors the backend's str.format: an unknown {field} or a stray brace makes it keep the plain title. */
function titleTemplateProblem(tpl: string): string | null {
  const stripped = tpl.replaceAll("{{", "").replaceAll("}}", "").replace(/\{(\w*)\}/g, (_, f: string) => (TITLE_FIELDS.includes(f) ? "" : `\u0000${f}`))
  const unknown = stripped.match(/\u0000(\w*)/)
  if (unknown) return unknown[1] ? `{${unknown[1]}} isn't a field.` : "Empty {} isn't a field."
  if (/[{}]/.test(stripped)) return "Unmatched { or }."
  return null
}

function previewTitle(tpl: string, channel: string) {
  const out = (tpl || "{title}")
    .replaceAll("{{", "\u0001").replaceAll("}}", "\u0002")
    .replaceAll("{title}", "Rainy night in Tokyo")
    .replaceAll("{mood}", "Rainy Day")
    .replaceAll("{length}", "1 hour")
    .replaceAll("{channel}", channel || "Your channel")
    .replaceAll("\u0001", "{").replaceAll("\u0002", "}")
    .trim()
  return out.length > 100 ? `${out.slice(0, 100)}… (cut at 100 characters)` : out
}

export function ChannelDialog({
  open,
  channel,
  onClose,
  onSaved,
}: {
  open: boolean
  channel: Channel | null
  onClose: () => void
  onSaved: (c: Channel) => void
}) {
  const [d, setD] = useState<ChannelInput>(EMPTY_CHANNEL)
  const [tags, setTags] = useState("")
  const [error, setError] = useState<string | null>(null)
  const styles = useApi(() => api.styles(), [])

  useEffect(() => {
    if (!open) return
    const base = channel ? { ...EMPTY_CHANNEL, ...channel } : EMPTY_CHANNEL
    setD(base)
    setTags(base.default_tags.join(", "))
    setError(null)
  }, [open, channel])

  const set = <K extends keyof ChannelInput>(k: K, v: ChannelInput[K]) => setD((x) => ({ ...x, [k]: v }))
  const isLofi = d.niche_id === "lofi"
  const grouped: Record<string, NonNullable<typeof styles.data>> = {}
  for (const s of styles.data ?? []) (grouped[s.category] ??= []).push(s)

  const save = async () => {
    const body = { ...d, default_tags: tags.split(",").map((t) => t.trim()).filter(Boolean) }
    try {
      const saved = channel ? await api.updateChannel(channel.id, body) : await api.createChannel(body)
      onSaved(saved)
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90svh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{channel ? `Edit ${channel.name}` : "Add channel"}</DialogTitle>
          <DialogDescription>Each channel has its own platform, niche, look and publishing defaults.</DialogDescription>
        </DialogHeader>

        <div className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="ch-name">Channel name</Label>
              <Input id="ch-name" value={d.name} onChange={(e) => set("name", e.target.value)} placeholder="e.g. Lofi Study Room" />
            </div>
            <div className="space-y-2">
              <Label>Platform</Label>
              <Select value={d.platform} onValueChange={(v) => set("platform", v as PlatformId)} disabled={!!channel?.connected}>
                <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>
                  {(Object.keys(PLATFORM_LABEL) as PlatformId[]).map((p) => (
                    <SelectItem key={p} value={p}>{PLATFORM_LABEL[p]}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label>Video format</Label>
              <Select value={d.niche_id} onValueChange={(v) => set("niche_id", v)}>
                <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>
                  {NICHES.map((n) => <SelectItem key={n.id} value={n.id}>{n.name}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label>Colour</Label>
              <div className="flex gap-2 pt-1">
                {COLORS.map((c) => (
                  <button
                    key={c}
                    type="button"
                    aria-label={`Colour ${c}`}
                    onClick={() => set("color", c)}
                    className="size-7 rounded-full ring-offset-2 ring-offset-background"
                    style={{ background: c, boxShadow: d.color === c ? `0 0 0 2px var(--background), 0 0 0 4px ${c}` : undefined }}
                  />
                ))}
              </div>
            </div>
          </div>

          <section className="space-y-3 rounded-xl border p-3">
            <div className="text-sm font-medium">Style</div>
            <div className="space-y-2">
              <Label>Image style (Flow)</Label>
              <Select value={d.image_style_id ?? ""} onValueChange={(v) => set("image_style_id", v)}>
                <SelectTrigger className="w-full"><SelectValue placeholder="Pick a style" /></SelectTrigger>
                <SelectContent>
                  {Object.entries(grouped).map(([cat, list]) => (
                    <SelectGroup key={cat}>
                      <SelectLabel>{cat}</SelectLabel>
                      {list.map((s) => <SelectItem key={s.id} value={s.id}>{s.name}</SelectItem>)}
                    </SelectGroup>
                  ))}
                </SelectContent>
              </Select>
            </div>
            {isLofi && (
              <>
                <div className="space-y-2">
                  <Label>Moods this channel posts</Label>
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {MOODS.map((m) => (
                      <label key={m.id} className="flex items-center gap-2 rounded-lg border px-2 py-1.5 text-sm">
                        <Checkbox
                          checked={d.mood_ids.includes(m.id)}
                          onCheckedChange={(on) =>
                            set("mood_ids", on ? [...d.mood_ids, m.id] : d.mood_ids.filter((x) => x !== m.id))
                          }
                        />
                        {m.emoji} {m.name}
                      </label>
                    ))}
                  </div>
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-2">
                    <Label>Loop animation</Label>
                    <Select value={d.visual.animation ?? "dust"} onValueChange={(v) => set("visual", { ...d.visual, animation: v })}>
                      <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                      <SelectContent>{ANIMATIONS.map((a) => <SelectItem key={a.id} value={a.id}>{a.name}</SelectItem>)}</SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-2">
                    <Label>Ambience</Label>
                    <Select value={d.visual.ambience_id ?? "vinyl"} onValueChange={(v) => set("visual", { ...d.visual, ambience_id: v })}>
                      <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                      <SelectContent>{AMBIENCES.map((a) => <SelectItem key={a.id} value={a.id}>{a.name}</SelectItem>)}</SelectContent>
                    </Select>
                  </div>
                </div>
              </>
            )}
          </section>

          <section className="space-y-3 rounded-xl border p-3">
            <div className="text-sm font-medium">Publishing defaults</div>
            <div className="space-y-2">
              <Label htmlFor="ch-tpl">Title template</Label>
              <Input id="ch-tpl" value={d.title_template} onChange={(e) => set("title_template", e.target.value)} aria-invalid={!!titleTemplateProblem(d.title_template)} />
              {titleTemplateProblem(d.title_template) ? (
                <p className="text-xs text-destructive">{titleTemplateProblem(d.title_template)} Titles will be posted unchanged.</p>
              ) : (
                <p className="text-xs text-muted-foreground">
                  Preview: <span className="font-medium text-foreground">{previewTitle(d.title_template, d.name)}</span>
                </p>
              )}
              <p className="text-xs text-muted-foreground">Use {"{title}"}, {"{mood}"}, {"{length}"}, {"{channel}"} — e.g. “{"{title}"} | {"{length}"} of {"{mood}"} lofi”.</p>
            </div>
            <div className="space-y-2">
              <Label htmlFor="ch-footer">Description footer</Label>
              <Textarea id="ch-footer" value={d.description_footer} onChange={(e) => set("description_footer", e.target.value)} placeholder="🔔 Subscribe for a new mix every week…" className="min-h-20 text-sm" />
            </div>
            <div className="space-y-2">
              <Label htmlFor="ch-tags">Default tags</Label>
              <Input id="ch-tags" value={tags} onChange={(e) => setTags(e.target.value)} placeholder="lofi, study music, chill beats" />
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-2">
                <Label>Default visibility</Label>
                <Select value={d.default_privacy} onValueChange={(v) => set("default_privacy", v as ChannelInput["default_privacy"])}>
                  <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="public">Public</SelectItem>
                    <SelectItem value="unlisted">Unlisted</SelectItem>
                    <SelectItem value="private">Private</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <label className="flex items-center justify-between gap-3 rounded-lg border p-2.5 text-sm">
                Notify subscribers
                <Switch checked={d.notify_subscribers} onCheckedChange={(v) => set("notify_subscribers", v)} />
              </label>
            </div>
          </section>
          {error && <p className="text-sm text-destructive">{error}</p>}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button onClick={save} disabled={!d.name.trim()}>{channel ? "Save channel" : "Add channel"}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
