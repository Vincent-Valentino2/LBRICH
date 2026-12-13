import { useEffect, useMemo, useRef, useState } from "react"
import {
  AlertTriangle, ArrowDown, ArrowUp, AudioLines, BookOpen, Check, ChevronDown, ChevronRight, Clapperboard, Copy, Download, FileJson, ImageIcon, Loader2,
  MapPin, Plus, Save, ScrollText, Sparkles, Trash2, Users, Wand2, X,
} from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Slider } from "@/components/ui/slider"
import { Switch } from "@/components/ui/switch"
import { Textarea } from "@/components/ui/textarea"
import { SoundButton, VoicePicker } from "@/components/cinematic/audio"
import { Field, Section } from "@/pages/cinematic-new"
import { api, useApi, type CinematicOptions, type CinematicPicture, type CinematicProblem } from "@/lib/api"
import {
  ACTS, estMinutes, FRAMES, friendlyWhere, FX_HINTS, GENRES, GRADE_NAMES, nextSceneId, nextShotId, packPrompt, PITCHES, RATES, refFor,
  scenesFromScript, scriptFromScenes, SHOT_KINDS, slugId, wordCount,
  type StoryCast, type StoryFile, type StoryScene, type StoryShot,
} from "@/lib/cinematic"
import { cn } from "@/lib/utils"

type Tab = "story" | "script" | "cast" | "places" | "sound" | "scenes" | "extras" | "pack"
const NONE = "__none"

function normalise(st: StoryFile): StoryFile {
  st.cast ??= []
  st.locations ??= []
  st.shorts ??= []
  st.scenes = (st.scenes ?? []).map((s) => ({ ...s, lines: s.lines ?? [], shots: s.shots ?? [] }))
  st.look ??= {}
  st.voice ??= { engine: "edge" }
  st.music ??= {}
  st.bible ??= {}
  st.thumbnail ??= {}
  return st
}

/** Edit everything in story.json: the story, cast, places, sound and every scene and shot. Saves the whole file. */
export function StoryEditor({ id, pictures, problems, onSaved }: {
  id: string; pictures: CinematicPicture[]; problems: CinematicProblem[]; onSaved: () => void
}) {
  const options = useApi(() => api.cinematicOptions(), [])
  const [st, setSt] = useState<StoryFile | null>(null)
  const [dirty, setDirty] = useState(false)
  const [saving, setSaving] = useState(false)
  const [tab, setTab] = useState<Tab>("scenes")
  const [openScene, setOpenScene] = useState<Set<string>>(new Set())

  useEffect(() => {
    api.cinematicStoryFile(id).then((s) => {
      const n = normalise(s)
      setSt(n)
      if (!n.scenes.length) setTab(n.cast?.some((c) => !c.design) ? "cast" : "scenes")
      else setOpenScene(new Set([n.scenes[0].id]))
    }).catch((e) => toast.error((e as Error).message))
  }, [id])

  const [saveError, setSaveError] = useState<string | null>(null)
  // Every change bumps the version; a save only clears "dirty" if nothing changed while it was in flight.
  const ver = useRef(0)
  const latest = useRef<{ st: StoryFile | null; dirty: boolean; onSaved: () => void }>({ st: null, dirty: false, onSaved })
  latest.current = { st, dirty, onSaved }

  const up = (fn: (d: StoryFile) => void) => {
    setSt((prev) => {
      if (!prev) return prev
      const d = structuredClone(prev)
      fn(d)
      return d
    })
    ver.current++
    setDirty(true)
  }
  const replaceAll = (next: StoryFile) => { setSt(normalise(next)); ver.current++; setDirty(true) }

  const save = async (quiet = false) => {
    if (!st) return
    const at = ver.current
    setSaving(true)
    try {
      const r = await api.saveCinematicStoryFile(id, st)
      if (ver.current === at) setDirty(false)
      setSaveError(null)
      onSaved()
      if (!quiet) toast.success(r.problems.length ? `Saved. ${r.problems.length} thing${r.problems.length === 1 ? "" : "s"} left to fill in` : "Saved")
    } catch (e) {
      setSaveError((e as Error).message)
      if (!quiet) toast.error((e as Error).message, { duration: 10000 })
    } finally {
      setSaving(false)
    }
  }

  // Autosave a moment after you stop typing, so switching tabs or pages never loses work.
  useEffect(() => {
    if (!dirty || saving) return
    const t = setTimeout(() => void save(true), 1200)
    return () => clearTimeout(t)
  }, [st, dirty, saving]) // eslint-disable-line react-hooks/exhaustive-deps
  // Leaving the editor with changes not yet saved: save them on the way out.
  useEffect(() => () => {
    const { st: last, dirty: d, onSaved: done } = latest.current
    if (d && last) api.saveCinematicStoryFile(id, last).then(done).catch((e) => toast.error(`Couldn't save your last changes: ${(e as Error).message}`))
  }, [id])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "s") { e.preventDefault(); void save() }
    }
    const onLeave = (e: BeforeUnloadEvent) => { if (dirty) e.preventDefault() }
    window.addEventListener("keydown", onKey)
    window.addEventListener("beforeunload", onLeave)
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("beforeunload", onLeave) }
  }) // eslint-disable-line react-hooks/exhaustive-deps

  const pic = useMemo(() => Object.fromEntries(pictures.map((p) => [p.key, p])), [pictures])
  if (!st || !options.data) return <Loader2 className="animate-spin text-muted-foreground" />
  const o = options.data

  const shotCount = st.scenes.reduce((a, s) => a + s.shots.length, 0)
  const TABS: { id: Tab; label: string; icon: typeof BookOpen; count?: number }[] = [
    { id: "story", label: "Story & look", icon: BookOpen },
    { id: "script", label: "Script", icon: ScrollText },
    { id: "cast", label: "Cast", icon: Users, count: st.cast!.length },
    { id: "places", label: "Places", icon: MapPin, count: st.locations!.length },
    { id: "sound", label: "Narrator & sound", icon: AudioLines },
    { id: "scenes", label: "Scenes & shots", icon: Clapperboard, count: st.scenes.length },
    { id: "extras", label: "Shorts & thumbnail", icon: ImageIcon },
    { id: "pack", label: "AI help & JSON", icon: Sparkles },
  ]

  const jump = (where: string) => {
    if (where.startsWith("REF-") || where === "cast") return setTab("cast")
    const sc = st.scenes.find((s) => where === s.id || where.startsWith(`${s.id}-`))
    setTab("scenes")
    if (sc) {
      setOpenScene((cur) => new Set(cur).add(sc.id))
      setTimeout(() => document.getElementById(`ed-${where}`)?.scrollIntoView({ behavior: "smooth", block: "center" }), 50)
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[220px_1fr]">
      <aside className="space-y-4 lg:sticky lg:top-4 lg:self-start">
        <nav className="flex flex-wrap gap-1 lg:flex-col">
          {TABS.map((t) => (
            <button key={t.id} type="button" onClick={() => setTab(t.id)}
              className={cn("flex items-center gap-2 rounded-md px-3 py-2 text-left text-sm transition-colors hover:bg-accent",
                tab === t.id && "bg-accent font-medium")}>
              <t.icon className="size-4 text-muted-foreground" />
              <span className="flex-1">{t.label}</span>
              {t.count !== undefined && <span className="text-xs tabular-nums text-muted-foreground">{t.count}</span>}
            </button>
          ))}
        </nav>
        <div className="rounded-lg border p-3 text-xs text-muted-foreground">
          <div className="text-foreground">{st.scenes.length} scenes · {shotCount} shots</div>
          {wordCount(st)} words of narration ≈ {estMinutes(st).toFixed(1)} min
        </div>
        {problems.length > 0 && (
          <div className="space-y-1.5 rounded-lg border border-amber-500/40 bg-amber-500/5 p-3 text-xs">
            <div className="flex items-center gap-1.5 font-medium text-amber-700 dark:text-amber-300">
              <AlertTriangle className="size-3.5" /> To fill in before drawing
            </div>
            <ul className="max-h-56 space-y-1 overflow-auto">
              {problems.slice(0, 30).map((p, i) => (
                <li key={i}><button type="button" className="text-left hover:underline" onClick={() => jump(p.where)}>
                  <span className="font-medium">{friendlyWhere(p.where, st)}</span> {p.what}
                </button></li>
              ))}
            </ul>
            {dirty && <p className="text-muted-foreground">Updates after the next save.</p>}
          </div>
        )}
      </aside>

      <div className="min-w-0 space-y-5 pb-20">
        {tab === "story" && <StoryTab st={st} up={up} o={o} />}
        {tab === "script" && <ScriptTab st={st} up={up} goScenes={() => setTab("scenes")} />}
        {tab === "pack" && <PackTab st={st} replaceAll={replaceAll} />}
        {tab === "cast" && <CastTab st={st} up={up} pic={pic} />}
        {tab === "places" && <PlacesTab st={st} up={up} o={o} />}
        {tab === "sound" && <SoundTab st={st} up={up} o={o} />}
        {tab === "scenes" && <ScenesTab st={st} up={up} o={o} pic={pic} open={openScene} setOpen={setOpenScene} />}
        {tab === "extras" && <ExtrasTab st={st} up={up} />}
      </div>

      <div className={cn("fixed inset-x-0 bottom-4 z-40 mx-auto flex w-fit items-center gap-3 rounded-full border bg-background/95 py-2 pl-5 shadow-lg backdrop-blur",
        saveError ? "border-destructive/60 pr-2" : "pr-5")}>
        <span className="flex items-center gap-1.5 text-sm text-muted-foreground">
          {saveError ? <><AlertTriangle className="size-4 text-destructive" /> Not saved: {saveError}</>
            : saving || dirty ? <><Loader2 className="size-4 animate-spin" /> Saving…</>
              : <><Check className="size-4 text-emerald-600" /> All changes saved</>}
        </span>
        {saveError && (
          <Button size="sm" className="rounded-full" onClick={() => save()} disabled={saving}><Save /> Try again</Button>
        )}
      </div>
    </div>
  )
}

type TabProps = { st: StoryFile; up: (fn: (d: StoryFile) => void) => void }

function Pick({ value, onChange, items, placeholder, className }: {
  value?: string | null; onChange: (v: string | undefined) => void; items: { value: string; label: string }[]; placeholder?: string; className?: string
}) {
  return (
    <Select value={value || NONE} onValueChange={(v) => onChange(v === NONE ? undefined : v)}>
      <SelectTrigger className={cn("w-full", className)}><SelectValue placeholder={placeholder} /></SelectTrigger>
      <SelectContent>
        {placeholder && <SelectItem value={NONE}>{placeholder}</SelectItem>}
        {items.map((i) => <SelectItem key={i.value} value={i.value}>{i.label}</SelectItem>)}
      </SelectContent>
    </Select>
  )
}

// ---------------- story & look ----------------
function StoryTab({ st, up, o }: TabProps & { o: CinematicOptions }) {
  const look = st.look!
  return (
    <>
      <Section title="The story">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Title" className="sm:col-span-2"><Input value={st.title} onChange={(e) => up((d) => { d.title = e.target.value })} /></Field>
          <Field label="Subtitle" className="sm:col-span-2"><Input value={st.subtitle ?? ""} onChange={(e) => up((d) => { d.subtitle = e.target.value })} /></Field>
          <Field label="Logline" className="sm:col-span-2">
            <Textarea className="min-h-16" value={st.bible!.logline ?? ""} onChange={(e) => up((d) => { d.bible!.logline = e.target.value })} />
          </Field>
          <Field label="Point-of-view rule" hint="what the camera is allowed to know" className="sm:col-span-2">
            <Textarea className="min-h-16" value={st.bible!.pov_rule ?? ""} onChange={(e) => up((d) => { d.bible!.pov_rule = e.target.value })} />
          </Field>
          <Field label="Whose eyes" hint="point-of-view character">
            <Pick value={st.pov} placeholder="Nobody in particular" onChange={(v) => up((d) => {
              d.pov = v ?? null
              const c = d.cast!.find((x) => x.id === v)
              if (c?.name) d.bible!.pov_rule = `We only see what ${c.name} sees or is told.`
            })} items={st.cast!.map((c) => ({ value: c.id, label: c.name || c.id }))} />
            {!st.cast!.length && <p className="text-xs text-muted-foreground">Add people in Cast first.</p>}
          </Field>
          <Field label="Target length" hint="minutes of narration">
            <Input type="number" min={1} max={60} value={st.target_minutes ?? ""} placeholder={`now ≈ ${estMinutes(st).toFixed(1)}`}
              onChange={(e) => up((d) => { d.target_minutes = e.target.value ? Number(e.target.value) : undefined })} />
          </Field>
          <Field label="Genre" className="sm:col-span-2">
            <div className="flex flex-wrap gap-2">
              <Pick className="w-48" value={st.genre} onChange={(v) => up((d) => { d.genre = v })} items={GENRES.filter((g) => o.genres[g.id]).map((g) => ({ value: g.id, label: g.name }))} />
              {st.genre && o.genres[st.genre] && (
                <Button variant="outline" size="sm" className="h-9" title="Replaces the visual style, grade, music note and narrator with this genre's starting set"
                  onClick={() => {
                    up((d) => {
                    const g = o.genres[d.genre!]
                    d.look = { ...d.look, style: g.style, grade: g.grade }
                    d.music = { ...d.music, rule: g.music }
                    d.voice = { ...d.voice, engine: "edge", id: g.voice }
                    })
                    toast.success("Applied the genre's look, music and narrator. Change any of it below or in Narrator & sound")
                  }}>
                  <Wand2 /> Use this genre's look &amp; sound
                </Button>
              )}
            </div>
          </Field>
          <Field label="Spoilers">
            <Pick value={st.spoilers ?? "full"} onChange={(v) => up((d) => { d.spoilers = v })}
              items={[{ value: "full", label: "Full story" }, { value: "half", label: "First half only" }, { value: "none", label: "No spoilers" }]} />
          </Field>
        </div>
      </Section>
      <Section title="Source film" description="Only for retellings. The credit goes in the video description.">
        <div className="grid gap-3 sm:grid-cols-[2fr_1fr_2fr]">
          <Field label="Film"><Input value={st.film?.title ?? ""} onChange={(e) => up((d) => { d.film = { ...(d.film ?? { title: "" }), title: e.target.value } })} /></Field>
          <Field label="Year"><Input inputMode="numeric" value={st.film?.year ?? ""} onChange={(e) => up((d) => { d.film = { ...(d.film ?? { title: "" }), year: Number(e.target.value) || null } })} /></Field>
          <Field label="Director"><Input value={st.film?.director ?? ""} onChange={(e) => up((d) => { d.film = { ...(d.film ?? { title: "" }), director: e.target.value } })} /></Field>
        </div>
      </Section>
      <Section title="Look" description="Added to every picture Flow draws, and to the final grade.">
        <Field label="Visual style">
          <Textarea className="min-h-20" value={look.style ?? ""} onChange={(e) => up((d) => { d.look!.style = e.target.value })} />
        </Field>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Colour grade">
            <Pick value={look.grade ?? "none"} onChange={(v) => up((d) => { d.look!.grade = v })} items={o.grades.map((g) => ({ value: g, label: GRADE_NAMES[g] ?? g }))} />
          </Field>
          <Field label={`Film grain · ${(look.grain ?? 0).toFixed(2)}`}>
            <Slider className="py-2.5" min={0} max={0.6} step={0.05} value={[look.grain ?? 0]} onValueChange={([v]) => up((d) => { d.look!.grain = v })} />
          </Field>
          <div className="flex items-center gap-3 pt-6">
            <Switch id="lb" checked={!!look.letterbox} onCheckedChange={(v) => up((d) => { d.look!.letterbox = v ? "2.39" : null })} />
            <Label htmlFor="lb">Cinema bars (2.39:1)</Label>
          </div>
        </div>
      </Section>
    </>
  )
}

// ---------------- cast ----------------
function CastTab({ st, up, pic }: TabProps & { pic: Record<string, CinematicPicture> }) {
  const [name, setName] = useState("")
  const add = () => {
    const n = name.trim()
    if (!n) return
    let id = slugId(n)
    while (st.cast!.some((c) => c.id === id)) id += "2"
    up((d) => { d.cast!.push({ id, ref: refFor(id), name: n, role: "", design: "" }) })
    setName("")
  }
  return (
    <>
      <div>
        <h2 className="text-lg font-semibold">Cast</h2>
        <p className="text-sm text-muted-foreground">
          Flow draws a reference sheet of each person first, then attaches it to every shot that names them, so faces stay the same.
          Describe an original look: never an actor.
        </p>
      </div>
      {st.cast!.map((c, i) => (
        <CastCard key={c.ref} c={c} picture={pic[c.ref]}
          onChange={(fn) => up((d) => fn(d.cast![i]))}
          onRemove={() => up((d) => { d.cast!.splice(i, 1) })} />
      ))}
      <Card className="flex-row items-center gap-2 border-dashed p-3">
        <Input value={name} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === "Enter" && add()} placeholder="New person’s name…" className="max-w-xs" />
        <Button variant="outline" onClick={add} disabled={!name.trim()}><Plus /> Add person</Button>
      </Card>
    </>
  )
}

function CastCard({ c, picture, onChange, onRemove }: { c: StoryCast; picture?: CinematicPicture; onChange: (fn: (c: StoryCast) => void) => void; onRemove: () => void }) {
  return (
    <Card className="flex-row gap-4 p-4">
      <div className="flex aspect-[4/3] w-40 shrink-0 items-center justify-center overflow-hidden rounded-md border bg-muted text-muted-foreground">
        {picture?.url ? <img src={picture.url} alt="" className="size-full object-cover" /> : <Users className="size-6" />}
      </div>
      <div className="min-w-0 flex-1 space-y-3">
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Name" className="w-48"><Input value={c.name ?? ""} onChange={(e) => onChange((x) => { x.name = e.target.value })} /></Field>
          <Field label="Role" className="min-w-40 flex-1"><Input value={c.role ?? ""} onChange={(e) => onChange((x) => { x.role = e.target.value })} placeholder="e.g. the one telling the story" /></Field>
          <div className="pb-1.5">
            <code className="rounded bg-muted px-1.5 py-0.5 text-xs" title="Write this in a shot's picture description to put this person in it">{c.ref}</code>
          </div>
          <Button variant="ghost" size="icon" onClick={onRemove} aria-label="Remove"><Trash2 /></Button>
        </div>
        <Field label="Look" hint="age, face, hair, clothes, posture">
          <Textarea className={cn("min-h-20", !c.design.trim() && "border-amber-500/60")} value={c.design}
            onChange={(e) => onChange((x) => { x.design = e.target.value })}
            placeholder="Describe an original look: age, face, hair, clothes, posture…" />
        </Field>
      </div>
    </Card>
  )
}

// ---------------- places ----------------
function PlacesTab({ st, up, o }: TabProps & { o: CinematicOptions }) {
  const [name, setName] = useState("")
  const add = () => {
    let id = slugId(name.trim())
    if (!name.trim()) return
    while (st.locations!.some((l) => l.id === id)) id += "2"
    up((d) => { d.locations!.push({ id, desc: "", ambience: null }) })
    setName("")
  }
  return (
    <>
      <div>
        <h2 className="text-lg font-semibold">Places</h2>
        <p className="text-sm text-muted-foreground">Each scene happens somewhere. A place's background sound plays quietly under all its scenes.</p>
      </div>
      <Card className="gap-0 divide-y py-0">
        {st.locations!.map((l, i) => (
          <div key={l.id} className="grid items-end gap-3 p-3 sm:grid-cols-[140px_1fr_220px_auto]">
            <Field label="Name"><PlaceName id={l.id} taken={st.locations!.map((x) => x.id)} onRename={(nid) => up((d) => {
              d.locations![i].id = nid
              d.scenes.forEach((sc) => { if (sc.location === l.id) sc.location = nid })
            })} /></Field>
            <Field label="What it looks like"><Input value={l.desc ?? ""} onChange={(e) => up((d) => { d.locations![i].desc = e.target.value })} placeholder="What it looks like…" /></Field>
            <Field label="Background sound">
              <div className="flex items-center gap-1">
                <Pick value={l.ambience} placeholder="Silence" onChange={(v) => up((d) => { d.locations![i].ambience = v ?? null })} items={o.beds.map((b) => ({ value: b, label: b }))} />
                {l.ambience && <SoundButton name={l.ambience} />}
              </div>
            </Field>
            <Button variant="ghost" size="icon" onClick={() => up((d) => { d.locations!.splice(i, 1) })} aria-label="Remove"><Trash2 /></Button>
          </div>
        ))}
        {!st.locations!.length && <p className="p-4 text-sm text-muted-foreground">No places yet.</p>}
      </Card>
      <Card className="flex-row items-center gap-2 border-dashed p-3">
        <Input value={name} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === "Enter" && add()} placeholder="New place, e.g. kitchen…" className="max-w-xs" />
        <Button variant="outline" onClick={add} disabled={!name.trim()}><Plus /> Add place</Button>
      </Card>
    </>
  )
}

// ---------------- sound ----------------
function SoundTab({ st, up, o }: TabProps & { o: CinematicOptions }) {
  const v = st.voice!
  const sample = st.scenes.flatMap((s) => s.lines).find((l) => l.say.trim())?.say
  return (
    <>
      <Section title="Narrator" description="Press play to hear each voice reading your first line. Changing the voice re-reads the narration on the next cut.">
        <VoicePicker value={v.id} rate={v.rate} pitch={v.pitch} sample={sample} onChange={(id) => up((d) => { d.voice = { ...d.voice, engine: "edge", id } })} />
        <div className="grid max-w-md gap-4 sm:grid-cols-2">
          <Field label="Speed"><Pick value={v.rate ?? "+0%"} onChange={(x) => up((d) => { d.voice!.rate = x })} items={RATES.map((r) => ({ value: r, label: r === "+0%" ? "Normal" : r }))} /></Field>
          <Field label="Pitch"><Pick value={v.pitch ?? "+0Hz"} onChange={(x) => up((d) => { d.voice!.pitch = x })} items={PITCHES.map((r) => ({ value: r, label: r === "+0Hz" ? "Normal" : r }))} /></Field>
        </div>
      </Section>
      <Section title="Music" description="A low drone runs under acts 3–5 and a sparse piano plays on the end card.">
        <Field label="Music rule" hint="a note for yourself and for AI-written packs">
          <Textarea className="min-h-16" value={st.music!.rule ?? ""} onChange={(e) => up((d) => { d.music!.rule = e.target.value })} />
        </Field>
      </Section>
      <Section title="Sound library" description="Every sound the edit can use. Use them as a place's background or on a shot. To use a real recording, put a file with the same name in media/cinematic/_sfx/ (e.g. rain-window.wav).">
        <div className="space-y-3">
          <SoundGrid title="Backgrounds (loop under a scene or shot)" names={o.beds} />
          <SoundGrid title="Hits (play once when a shot starts)" names={o.hits} />
        </div>
      </Section>
    </>
  )
}

function SoundGrid({ title, names }: { title: string; names: string[] }) {
  return (
    <div className="space-y-1.5">
      <div className="text-xs font-medium text-muted-foreground">{title}</div>
      <div className="flex flex-wrap gap-1.5">
        {names.map((n) => (
          <span key={n} className="inline-flex items-center gap-0.5 rounded-full border py-0.5 pl-0.5 pr-2.5 text-xs"><SoundButton name={n} />{n}</span>
        ))}
      </div>
    </div>
  )
}

// ---------------- scenes ----------------
function ScenesTab({ st, up, o, pic, open, setOpen }: TabProps & {
  o: CinematicOptions; pic: Record<string, CinematicPicture>; open: Set<string>; setOpen: (s: Set<string>) => void
}) {
  const toggle = (id: string) => { const n = new Set(open); if (n.has(id)) n.delete(id); else n.add(id); setOpen(n) }
  const addScene = () => {
    const id = nextSceneId(st.scenes)
    const last = st.scenes.at(-1)
    up((d) => { d.scenes.push({ id, act: last?.act ?? 1, name: "", location: last?.location, lines: [{ say: "" }], shots: [{ id: `${id}-01`, kind: "still", frame: "wide, static", keyframe: "", move: "push-in slow", dur: 6 }] }) })
    setOpen(new Set(open).add(id))
  }
  return (
    <>
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex-1">
          <h2 className="text-lg font-semibold">Scenes &amp; shots</h2>
          <p className="text-sm text-muted-foreground">
            A scene is a few lines of narration over a few shots. Each shot is one picture; it cuts in on its cue word.
          </p>
        </div>
        {st.scenes.length > 1 && (
          <Button variant="ghost" size="sm" onClick={() => setOpen(open.size ? new Set() : new Set(st.scenes.map((s) => s.id)))}>
            {open.size ? "Collapse all" : "Expand all"}
          </Button>
        )}
      </div>
      {st.scenes.map((sc, i) => (
        <SceneCard key={sc.id} st={st} sc={sc} i={i} o={o} pic={pic} open={open.has(sc.id)} toggle={() => toggle(sc.id)}
          change={(fn) => up((d) => fn(d.scenes[i]))}
          move={(dir) => up((d) => { const [x] = d.scenes.splice(i, 1); d.scenes.splice(i + dir, 0, x) })}
          remove={() => { if (confirm(`Delete scene ${sc.id} and its ${sc.shots.length} shots?`)) up((d) => { d.scenes.splice(i, 1) }) }} />
      ))}
      {!st.scenes.length && (
        <Card className="items-center gap-2 p-8 text-center text-sm text-muted-foreground">
          No scenes yet. Start with the cold open: the image that hooks the viewer before the story begins.
        </Card>
      )}
      <Button variant="outline" className="w-full border-dashed" onClick={addScene}><Plus /> Add scene</Button>
    </>
  )
}

function SceneCard({ st, sc, i, o, pic, open, toggle, change, move, remove }: {
  st: StoryFile; sc: StoryScene; i: number; o: CinematicOptions; pic: Record<string, CinematicPicture>; open: boolean; toggle: () => void
  change: (fn: (s: StoryScene) => void) => void; move: (dir: -1 | 1) => void; remove: () => void
}) {
  const words = useMemo(() => [...new Set(sc.lines.flatMap((l) => l.say.toLowerCase().match(/[a-z0-9']+/g) ?? []))], [sc.lines])
  const said = sc.lines.map((l) => l.say).join(" ").trim()
  return (
    <Card id={`ed-${sc.id}`} className="gap-0 py-0">
      <div className="flex items-center gap-2 p-3">
        <button type="button" onClick={toggle} className="flex min-w-0 flex-1 items-center gap-2 text-left">
          {open ? <ChevronDown className="size-4 shrink-0" /> : <ChevronRight className="size-4 shrink-0" />}
          <span className="font-mono text-xs text-muted-foreground">{sc.id}</span>
          <span className="shrink-0 rounded bg-muted px-1.5 py-0.5 text-[11px]">{ACTS[sc.act ?? 1] ?? `Act ${sc.act}`}</span>
          <span className="truncate font-medium">{sc.name || <span className="text-muted-foreground italic">Untitled scene</span>}</span>
          {!open && <span className="hidden truncate text-xs text-muted-foreground md:inline">— {said || "no narration"}</span>}
          <span className="ml-auto shrink-0 text-xs text-muted-foreground">{sc.shots.length} shot{sc.shots.length === 1 ? "" : "s"}</span>
        </button>
        <Button variant="ghost" size="icon" className="size-7" disabled={i === 0} onClick={() => move(-1)} aria-label="Move up"><ArrowUp /></Button>
        <Button variant="ghost" size="icon" className="size-7" disabled={i === st.scenes.length - 1} onClick={() => move(1)} aria-label="Move down"><ArrowDown /></Button>
        <Button variant="ghost" size="icon" className="size-7" onClick={remove} aria-label="Delete scene"><Trash2 /></Button>
      </div>
      {open && (
        <div className="space-y-5 border-t p-4">
          <div className="grid gap-3 sm:grid-cols-[2fr_1fr_1fr]">
            <Field label="Scene name"><Input value={sc.name ?? ""} onChange={(e) => change((s) => { s.name = e.target.value })} placeholder="Scene name…" /></Field>
            <Field label="Part">
              <Pick value={String(sc.act ?? 1)} onChange={(v) => change((s) => { s.act = Number(v ?? 1) })} items={ACTS.map((a, k) => ({ value: String(k), label: a }))} />
            </Field>
            <Field label="Place">
              <Pick value={sc.location} placeholder="Nowhere (black)" onChange={(v) => change((s) => { s.location = v })} items={st.locations!.map((l) => ({ value: l.id, label: l.id }))} />
            </Field>
          </div>

          <div className="space-y-2">
            <Label>Narration</Label>
            {sc.lines.map((l, k) => (
              <div key={k} className="flex items-start gap-2">
                <span className="w-5 pt-2 text-right text-xs text-muted-foreground">{k + 1}</span>
                <Textarea className="min-h-12 flex-1" value={l.say} onChange={(e) => change((s) => { s.lines[k].say = e.target.value })}
                  placeholder="What the narrator says. One or two short sentences." />
                <div className="w-24 space-y-0.5">
                  <Input type="number" step={0.25} min={0} max={6} value={l.hold_after ?? ""} placeholder="0.35"
                    onChange={(e) => change((s) => { s.lines[k].hold_after = e.target.value === "" ? undefined : Number(e.target.value) })} />
                  <div className="text-[10px] text-muted-foreground">pause after (s)</div>
                </div>
                <Button variant="ghost" size="icon" onClick={() => change((s) => { s.lines.splice(k, 1) })} aria-label="Remove line"><X /></Button>
              </div>
            ))}
            <Button variant="ghost" size="sm" onClick={() => change((s) => { s.lines.push({ say: "" }) })}><Plus /> Add line</Button>
          </div>

          <div className="space-y-3">
            <Label>Shots</Label>
            {sc.shots.map((sh, k) => (
              <ShotEditor key={sh.id} st={st} sh={sh} o={o} picture={pic[sh.id]} words={words} first={k === 0} last={k === sc.shots.length - 1}
                change={(fn) => change((s) => fn(s.shots[k]))}
                move={(dir) => change((s) => { const [x] = s.shots.splice(k, 1); s.shots.splice(k + dir, 0, x) })}
                remove={() => change((s) => { s.shots.splice(k, 1) })} />
            ))}
            <div className="flex flex-wrap gap-2">
              {SHOT_KINDS.map((kd) => (
                <Button key={kd.id} variant="outline" size="sm" title={kd.hint}
                  onClick={() => change((s) => {
                    const id = nextShotId(s)
                    s.shots.push(kd.id === "video" ? { id, kind: "video", frame: "wide, static", keyframe: "", motion: "", dur: 6 }
                      : kd.id === "still" ? { id, kind: "still", frame: "medium, eye level", keyframe: "", move: "push-in slow", dur: 6 }
                        : kd.id === "title" ? { id, kind: "title", text: "", dur: 3 } : { id, kind: "black", dur: 2 })
                  })}>
                  <Plus /> {kd.name}
                </Button>
              ))}
            </div>
          </div>
        </div>
      )}
    </Card>
  )
}

function ShotEditor({ st, sh, o, picture, words, first, last, change, move, remove }: {
  st: StoryFile; sh: StoryShot; o: CinematicOptions; picture?: CinematicPicture; words: string[]; first: boolean; last: boolean
  change: (fn: (s: StoryShot) => void) => void; move: (dir: -1 | 1) => void; remove: () => void
}) {
  const drawn = sh.kind === "video" || sh.kind === "still"
  const listId = `cues-${sh.id}`
  const frameList = `frames-${sh.id}`
  const toggleIn = (key: "fx" | "sfx", name: string) => change((s) => {
    const cur = new Set(s[key] ?? [])
    if (cur.has(name)) cur.delete(name); else cur.add(name)
    s[key] = [...cur]
    if (!s[key]!.length) delete s[key]
  })
  return (
    <div id={`ed-${sh.id}`} className="rounded-lg border bg-muted/20 p-3">
      <div className="flex gap-3">
        <div className="hidden w-36 shrink-0 space-y-1.5 sm:block">
          <div className="flex aspect-video items-center justify-center overflow-hidden rounded-md border bg-neutral-900 p-1 text-center text-[10px] text-neutral-400">
            {picture?.url ? <img src={picture.url} alt="" className="size-full object-cover" /> : drawn ? <ImageIcon className="size-4" /> : sh.kind === "title" ? (sh.text || "Title") : "Black"}
          </div>
          <div className="flex items-center justify-between">
            <span className="font-mono text-[11px] text-muted-foreground">{sh.id}</span>
            <span className="flex">
              <Button variant="ghost" size="icon" className="size-6" disabled={first} onClick={() => move(-1)} aria-label="Move up"><ArrowUp className="size-3" /></Button>
              <Button variant="ghost" size="icon" className="size-6" disabled={last} onClick={() => move(1)} aria-label="Move down"><ArrowDown className="size-3" /></Button>
              <Button variant="ghost" size="icon" className="size-6" onClick={remove} aria-label="Delete shot"><Trash2 className="size-3" /></Button>
            </span>
          </div>
        </div>

        <div className="min-w-0 flex-1 space-y-3">
          <div className="flex flex-wrap items-end gap-2">
            <div className="inline-flex rounded-md border bg-background p-0.5">
              {SHOT_KINDS.map((kd) => (
                <button key={kd.id} type="button" title={kd.hint} onClick={() => change((s) => { s.kind = kd.id })}
                  className={cn("rounded px-2 py-1 text-xs", sh.kind === kd.id ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground")}>
                  {kd.name}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-1">
              <Input type="number" min={1} max={20} step={0.5} className="h-8 w-16" value={sh.dur ?? 6} onChange={(e) => change((s) => { s.dur = Number(e.target.value) || 6 })} />
              <span className="text-xs text-muted-foreground">sec</span>
            </div>
            {drawn && (
              <div className="min-w-40 flex-1">
                <Input className="h-8" list={frameList} value={sh.frame ?? ""} onChange={(e) => change((s) => { s.frame = e.target.value })} placeholder="Camera: wide, static" />
                <datalist id={frameList}>{FRAMES.map((f) => <option key={f} value={f} />)}</datalist>
              </div>
            )}
            <div className="w-36">
              <Input className="h-8" list={listId} value={sh.cue ?? ""} onChange={(e) => change((s) => { s.cue = e.target.value || undefined })} placeholder="Cue word" title="The shot cuts in when the narrator says this word" />
              <datalist id={listId}>{words.map((w) => <option key={w} value={w} />)}</datalist>
            </div>
          </div>

          {drawn && (
            <div className="space-y-1">
              <Textarea className={cn("min-h-16", !(sh.keyframe ?? "").trim() && "border-amber-500/60")} value={sh.keyframe ?? ""}
                onChange={(e) => change((s) => { s.keyframe = e.target.value })}
                placeholder="What the picture shows. Put people in with the buttons below (their REF tag)…" />
              {!!st.cast!.length && (
                <div className="flex flex-wrap items-center gap-1 text-[11px] text-muted-foreground">
                  Insert:
                  {st.cast!.map((c) => (
                    <button key={c.ref} type="button" className="rounded border bg-background px-1.5 py-0.5 font-mono hover:bg-accent"
                      onClick={() => change((s) => { s.keyframe = `${(s.keyframe ?? "").trimEnd()} ${c.ref} `.trimStart() })}>{c.ref}</button>
                  ))}
                </div>
              )}
            </div>
          )}
          {sh.kind === "title" && (
            <Textarea className="min-h-12" value={sh.text ?? ""} onChange={(e) => change((s) => { s.text = e.target.value })} placeholder="Words on black…" />
          )}

          {sh.kind === "video" && (
            <Field label="What moves" hint="for Veo or a web app">
              <Input value={sh.motion ?? ""} onChange={(e) => change((s) => { s.motion = e.target.value })} placeholder="The one small thing that moves…" />
            </Field>
          )}
          {sh.kind === "still" && (
            <div className="flex flex-wrap gap-1">
              <span className="self-center pr-1 text-xs text-muted-foreground">Camera move</span>
              {o.moves.map((m) => (
                <button key={m} type="button" onClick={() => change((s) => { s.move = m })}
                  className={cn("rounded-full border px-2 py-0.5 text-xs", (sh.move ?? "push-in slow") === m ? "border-primary bg-primary/10 text-foreground" : "text-muted-foreground hover:bg-accent")}>{m}</button>
              ))}
            </div>
          )}

          {drawn && (
            <div className="space-y-1">
              <div className="flex items-center gap-1 text-xs text-muted-foreground"><Wand2 className="size-3" /> Free effects (made here, no credits)</div>
              <div className="flex flex-wrap gap-1">
                {o.effects.map((fx) => (
                  <button key={fx} type="button" title={FX_HINTS[fx]} onClick={() => toggleIn("fx", fx)}
                    className={cn("rounded-full border px-2 py-0.5 text-xs", sh.fx?.includes(fx) ? "border-sky-500 bg-sky-500/15 text-foreground" : "text-muted-foreground hover:bg-accent")}>{fx}</button>
                ))}
              </div>
            </div>
          )}

          <div className="space-y-1">
            <div className="flex items-center gap-1 text-xs text-muted-foreground"><AudioLines className="size-3" /> Sounds on this shot</div>
            <div className="flex flex-wrap items-center gap-1">
              {(sh.sfx ?? []).map((n) => (
                <span key={n} className="inline-flex items-center gap-0.5 rounded-full border border-emerald-500/60 bg-emerald-500/10 py-0.5 pl-0.5 pr-1 text-xs">
                  <SoundButton name={n} />{n}
                  <button type="button" onClick={() => toggleIn("sfx", n)} aria-label={`Remove ${n}`} className="rounded-full p-0.5 hover:bg-muted"><X className="size-3" /></button>
                </span>
              ))}
              <Select value="" onValueChange={(v) => toggleIn("sfx", v)}>
                <SelectTrigger size="sm" className="h-7 w-auto gap-1 text-xs"><Plus className="size-3" /><SelectValue placeholder="Add sound" /></SelectTrigger>
                <SelectContent>
                  {[...o.hits, ...o.beds].filter((n) => !sh.sfx?.includes(n)).map((n) => (
                    <SelectItem key={n} value={n}>{n} <span className="text-muted-foreground">· {o.hits.includes(n) ? "hit" : "background"}</span></SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

// ---------------- shorts & thumbnail ----------------
function ExtrasTab({ st, up }: TabProps) {
  const sceneItems = st.scenes.map((s) => ({ value: s.id, label: `${s.id} ${s.name ?? ""}` }))
  return (
    <>
      <Section title="Thumbnail" description="Flow draws the picture; the words go on top in big letters.">
        <div className="grid gap-4 sm:grid-cols-[1fr_200px]">
          <Field label="Picture">
            <Textarea className="min-h-16" value={st.thumbnail!.keyframe ?? ""} onChange={(e) => up((d) => { d.thumbnail!.keyframe = e.target.value })}
              placeholder="What the thumbnail picture shows…" />
          </Field>
          <Field label="Words" hint="2–3"><Input value={st.thumbnail!.text ?? ""} onChange={(e) => up((d) => { d.thumbnail!.text = e.target.value })} placeholder="2–3 BIG WORDS" /></Field>
        </div>
      </Section>
      <Section title="Shorts" description="Vertical clips cut from a run of scenes, with a hook line on top. Each one ends by pointing to the full story.">
        {st.shorts!.map((s, i) => (
          <div key={s.id} className="grid items-end gap-3 rounded-lg border p-3 sm:grid-cols-[1fr_1fr_120px_120px_auto]">
            <Field label="Title"><Input value={s.title} onChange={(e) => up((d) => { d.shorts![i].title = e.target.value })} /></Field>
            <Field label="Hook on screen"><Input value={s.hook} onChange={(e) => up((d) => { d.shorts![i].hook = e.target.value })} /></Field>
            <Field label="From"><Pick value={s.from} onChange={(v) => up((d) => { d.shorts![i].from = v ?? "" })} items={sceneItems} /></Field>
            <Field label="To"><Pick value={s.to} onChange={(v) => up((d) => { d.shorts![i].to = v ?? "" })} items={sceneItems} /></Field>
            <Button variant="ghost" size="icon" onClick={() => up((d) => { d.shorts!.splice(i, 1) })} aria-label="Remove"><Trash2 /></Button>
          </div>
        ))}
        <Button variant="outline" size="sm" disabled={!st.scenes.length}
          onClick={() => up((d) => {
            const n = Math.max(0, ...d.shorts!.map((s) => Number(s.id.replace(/\D/g, "")) || 0)) + 1
            d.shorts!.push({ id: `short-${n}`, title: "", hook: "", from: d.scenes[0].id, to: d.scenes[Math.min(1, d.scenes.length - 1)].id, end_card: "The full story is on the channel." })
          })}><Plus /> Add short</Button>
      </Section>
    </>
  )
}

// ---------------- place name (rename on blur, so scenes follow) ----------------
function PlaceName({ id, taken, onRename }: { id: string; taken: string[]; onRename: (id: string) => void }) {
  const [v, setV] = useState(id)
  useEffect(() => setV(id), [id])
  const commit = () => {
    const nid = slugId(v)
    if (!v.trim() || nid === id) return setV(id)
    if (taken.includes(nid)) { toast.error(`There's already a place called ${nid}`); return setV(id) }
    onRename(nid)
  }
  return <Input value={v} onChange={(e) => setV(e.target.value)} onBlur={commit} onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()} />
}

// ---------------- script: all narration as plain text ----------------
function ScriptTab({ st, up, goScenes }: TabProps & { goScenes: () => void }) {
  const fromStory = useMemo(() => scriptFromScenes(st.scenes), [st.scenes])
  const [text, setText] = useState(fromStory)
  const changed = text.trim() !== fromStory.trim()
  useEffect(() => { if (!changed) setText(fromStory) }, [fromStory]) // eslint-disable-line react-hooks/exhaustive-deps
  const preview = useMemo(() => scenesFromScript(text, st.scenes), [text, st.scenes])
  const words = text.replace(/^#.*$/gm, "").replace(/\[[\d.]+s?\]/g, "").trim().split(/\s+/).filter(Boolean).length
  const dropped = st.scenes.slice(preview.length)

  const apply = () => {
    if (dropped.length && !confirm(`The script has ${preview.length} scenes; the story has ${st.scenes.length}. Delete the last ${dropped.length} scene${dropped.length === 1 ? "" : "s"} and their shots?`)) return
    up((d) => { d.scenes = scenesFromScript(text, d.scenes) })
    toast.success("Script applied to the scenes")
  }

  return (
    <>
      <div>
        <h2 className="text-lg font-semibold">Script</h2>
        <p className="text-sm text-muted-foreground">
          Write or paste the whole narration here, like a document. Each <code className="rounded bg-muted px-1">## heading</code> starts a scene, every
          other line is one thing the narrator says, and <code className="rounded bg-muted px-1">[1.5]</code> at the end of a line is a pause after it.
          Applying keeps each scene's shots; new scenes get one picture to describe in Scenes &amp; shots.
        </p>
      </div>
      <Textarea value={text} onChange={(e) => setText(e.target.value)} className="min-h-[28rem] font-mono text-sm leading-relaxed"
        placeholder={"## Cold open\nThe first thing the narrator says.\nA short line, then a pause. [1.5]\n\n## The next scene\n…"} />
      <div className="sticky bottom-16 flex flex-wrap items-center gap-3 rounded-lg border bg-background/95 p-3 text-sm backdrop-blur">
        <span className="flex-1 text-muted-foreground">
          {preview.length} scenes · {words} words ≈ {(words / 140).toFixed(1)} min
          {typeof st.target_minutes === "number" && ` (aim: ${st.target_minutes} min)`}
          {changed && " · not applied yet"}
        </span>
        {changed && <Button variant="ghost" size="sm" onClick={() => setText(fromStory)}>Discard</Button>}
        <Button size="sm" disabled={!changed} onClick={apply}><Check /> Apply to scenes</Button>
        <Button size="sm" variant="outline" onClick={goScenes}><Clapperboard /> Scenes &amp; shots</Button>
      </div>
    </>
  )
}

// ---------------- AI help & the raw pack ----------------
function PackTab({ st, replaceAll }: { st: StoryFile; replaceAll: (s: StoryFile) => void }) {
  const json = useMemo(() => JSON.stringify(st, null, 2), [st])
  const [text, setText] = useState("")
  const [ask, setAsk] = useState("")
  const film = st.film?.title ? `${st.film.title}${st.film.year ? ` (${st.film.year})` : ""}${st.film.director ? `, ${st.film.director}` : ""}` : undefined
  const povName = st.cast!.find((c) => c.id === st.pov)?.name ?? st.pov ?? ""

  const copyAi = () => {
    const base = packPrompt({ title: st.title, genre: st.genre ?? "horror", pov: povName, film, logline: st.bible?.logline,
      minutes: typeof st.target_minutes === "number" ? st.target_minutes : 9 })
    const have = st.scenes.length || st.cast!.some((c) => c.design)
    navigator.clipboard?.writeText(`${base}${ask.trim() ? `\n\nAlso: ${ask.trim()}` : ""}${have ? `\n\nHere is what I have so far. Keep every id that exists (cast ids, scene ids, shot ids), keep what is already good, and fill in or improve the rest. Return the whole pack.\n\n${json}` : ""}`)
    toast.success("Prompt copied. Paste it into an AI chat, then paste its answer below")
  }

  const apply = () => {
    let next: StoryFile
    try {
      const raw = text.trim().replace(/^```(?:json)?\s*/, "").replace(/```$/, "")
      next = JSON.parse(raw)
    } catch (e) {
      toast.error(`That isn't valid JSON: ${(e as Error).message}`, { duration: 10000 })
      return
    }
    if (!next || typeof next !== "object" || !next.title || !Array.isArray(next.scenes)) {
      toast.error("That doesn't look like a story pack: it needs a title and a scenes list")
      return
    }
    if (!confirm("Replace this story with the pasted pack? Pictures already drawn stay wherever the shot ids match.")) return
    replaceAll({ ...next, format: "cinematic", channel_id: st.channel_id ?? next.channel_id } as StoryFile)
    setText("")
    toast.success(`Loaded “${next.title}”: ${next.scenes.length} scenes`)
  }

  return (
    <>
      <Section title="Have an AI chat write or finish it" description="Copies a prompt with the pack format, your story so far and your notes. Paste it into any AI chat, then paste its answer below.">
        <Field label="Anything to add" hint="optional">
          <Textarea className="min-h-16" value={ask} onChange={(e) => setAsk(e.target.value)}
            placeholder="e.g. make it 12 minutes, more scenes in the second half, a quieter ending, write it for a teenage audience…" />
        </Field>
        <Button variant="outline" onClick={copyAi}><Copy /> Copy prompt</Button>
      </Section>
      <Section title="Paste a pack" description="A whole story.json from an AI chat or a file. It replaces this story (it keeps the channel).">
        <Textarea value={text} onChange={(e) => setText(e.target.value)} className="min-h-48 font-mono text-xs" placeholder="Paste the JSON here…" />
        <Button onClick={apply} disabled={text.trim().length < 2}><FileJson /> Load pack</Button>
      </Section>
      <Section title="This story as JSON" description="For backups, version control, or editing by hand somewhere else.">
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={() => { navigator.clipboard?.writeText(json); toast.success("Copied") }}><Copy /> Copy</Button>
          <Button variant="outline" size="sm" asChild>
            <a href={`data:application/json;charset=utf-8,${encodeURIComponent(json)}`} download={`${slugId(st.title)}.story.json`}><Download /> Download</a>
          </Button>
        </div>
        <pre className="max-h-80 overflow-auto rounded-md bg-muted p-3 text-[11px]">{json}</pre>
      </Section>
    </>
  )
}
