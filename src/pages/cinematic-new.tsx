import { useRef, useState } from "react"
import { useNavigate, useSearchParams } from "react-router-dom"
import { ArrowRight, Bot, ChevronDown, Copy, FileJson, Film, Loader2, PenLine, Sparkles, Upload } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Slider } from "@/components/ui/slider"
import { Switch } from "@/components/ui/switch"
import { Textarea } from "@/components/ui/textarea"
import { VoicePicker } from "@/components/cinematic/audio"
import { FlowConnect } from "@/components/accounts/flow-connect"
import { ChannelPicker } from "@/components/channels/channel-picker"
import { ClaudeWriter } from "@/components/scripts/claude-writer"
import { api, useApi, type Channel } from "@/lib/api"
import { GENRES, GRADE_NAMES, packPrompt, RATES, scenesFromScript } from "@/lib/cinematic"
import { cn } from "@/lib/utils"
import { FlowActionBar, FlowHeader, FlowSection } from "@/components/flow/flow-kit"

type Path = "claude" | "scratch" | "import"

/** New cinematic story: fill in the basics and write the rest in the editor, or import a full pack. */
export function CinematicNewPage() {
  const nav = useNavigate()
  const [params] = useSearchParams()
  const options = useApi(() => api.cinematicOptions(), [])
  const [path, setPath] = useState<Path>(params.get("path") === "scratch" ? "scratch" : params.get("path") === "import" ? "import" : "claude")
  const [notes, setNotes] = useState("")
  const [busy, setBusy] = useState(false)

  const [genre, setGenre] = useState("horror")
  const [title, setTitle] = useState(params.get("title") ?? "")
  const [subtitle, setSubtitle] = useState("")
  const [fromFilm, setFromFilm] = useState(false)
  const [film, setFilm] = useState({ title: "", year: "", director: "" })
  const [logline, setLogline] = useState("")
  const [pov, setPov] = useState("")
  const [spoilers, setSpoilers] = useState("full")
  const [voice, setVoice] = useState<string>()
  const [minutes, setMinutes] = useState(9)
  const channels = useApi(() => api.channels(), [])
  const [channel, setChannel] = useState<Channel | null>(null)

  const genreVoice = options.data?.genres[genre]?.voice
  const chosenVoice = voice ?? genreVoice ?? "en-US-AndrewNeural"

  // "Make it yours": undefined means "the genre's default"
  const [style, setStyle] = useState<string>()
  const [grade, setGrade] = useState<string>()
  const [grain, setGrain] = useState<number>()
  const [bars, setBars] = useState(true)
  const [rate, setRate] = useState<string>()
  const [script, setScript] = useState("")
  const [showScript, setShowScript] = useState(false)
  const g = options.data?.genres[genre]

  const [text, setText] = useState("")
  const fileRef = useRef<HTMLInputElement>(null)

  const create = async () => {
    setBusy(true)
    try {
      const r = await api.newCinematic({
        title, subtitle, genre, pov, logline, spoilers, voice: chosenVoice, channel_id: channel?.id ?? null,
        film: fromFilm && film.title ? { title: film.title, year: Number(film.year) || null, director: film.director } : null,
        look: { style: style?.trim() || undefined, grade, grain, letterbox: bars ? "2.39" : null },
        rate, target_minutes: minutes,
      })
      if (script.trim()) {
        const st = await api.cinematicStoryFile(r.id)
        st.scenes = scenesFromScript(script, [])
        await api.saveCinematicStoryFile(r.id, st)
      }
      toast.success(`“${r.title}” created. ${script.trim() ? "Your script is in. Now describe the pictures" : "Now add the cast and the scenes"}`)
      nav(`/cinematic/${r.id}?tab=write`)
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const importText = async (t: string) => {
    setBusy(true)
    try {
      const r = await api.importCinematic(t)
      toast.success(r.created ? `Imported “${r.title}”` : `Updated “${r.title}”. Pictures already drawn are kept`)
      nav(`/cinematic/${r.id}`)
    } catch (e) {
      toast.error((e as Error).message, { duration: 12000 })
    } finally {
      setBusy(false)
    }
  }

  const copyPrompt = () => {
    navigator.clipboard?.writeText(packPrompt({
      title: title || "(pick a story)", genre, pov, logline, minutes,
      film: fromFilm && film.title ? `${film.title}${film.year ? ` (${film.year})` : ""}${film.director ? `, ${film.director}` : ""}` : undefined,
    }))
    toast.success("Prompt copied. Paste it into an AI chat, then paste its answer below")
  }

  return (
    <div className="mx-auto max-w-4xl">
      <FlowHeader format="cinematic" back="/cinematic" title="New story" meta="One story told like a short film, from inside one character's head." />

      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <PathCard active={path === "claude"} onClick={() => setPath("claude")} icon={Bot} title="Claude writes it"
          text="Fill in the basics. Claude asks a few questions, then writes the whole story pack." />
        <PathCard active={path === "scratch"} onClick={() => setPath("scratch")} icon={PenLine} title="Write it here"
          text="Fill in the basics now. Add the cast, places and scenes in the story editor next." />
        <PathCard active={path === "import"} onClick={() => setPath("import")} icon={FileJson} title="Import a story pack"
          text="Already have a story.json, or want an AI chat to write the whole thing? Paste it in." />
      </div>

      {path !== "import" ? (
        <div className="space-y-4">
          <Section n={1} title="What kind of story?" description="Sets the starting look, grade, music and narrator. You can change all of it later.">
            <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-5">
              {GENRES.map((g) => (
                <button key={g.id} type="button" onClick={() => { setGenre(g.id); setVoice(undefined) }}
                  className={cn("rounded-lg border p-3 text-left transition-colors hover:bg-accent", genre === g.id && "border-primary bg-primary/5 ring-1 ring-primary")}>
                  <div className="text-sm font-medium">{g.name}</div>
                  <div className="text-xs text-muted-foreground">{g.hint}</div>
                </button>
              ))}
            </div>
            {options.data?.genres[genre] && (
              <p className="text-xs text-muted-foreground"><span className="font-medium text-foreground">Look:</span> {options.data.genres[genre].style}</p>
            )}
          </Section>

          <Section n={2} title="The story" description="The title is the video's title on YouTube.">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Title" className="sm:col-span-2">
                <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Film name (year) — the hook in a few words" />
              </Field>
              <Field label="Channel" hint="where it will be posted" className="sm:col-span-2">
                <ChannelPicker channels={channels.data ?? null} value={channel?.id} onChange={setChannel} className="w-full sm:w-72" />
              </Field>
              <Field label="Subtitle" hint="optional" className="sm:col-span-2">
                <Input value={subtitle} onChange={(e) => setSubtitle(e.target.value)} placeholder="e.g. The whole story, from one character’s side" />
              </Field>
              <Field label="In one sentence" hint="the logline" className="sm:col-span-2">
                <Textarea value={logline} onChange={(e) => setLogline(e.target.value)} className="min-h-16"
                  placeholder="e.g. Who wants what, and what stands in the way, in one sentence" />
              </Field>
              <div className="flex items-center gap-3 sm:col-span-2">
                <Switch id="film" checked={fromFilm} onCheckedChange={setFromFilm} />
                <Label htmlFor="film" className="flex items-center gap-1.5"><Film className="size-4" /> Retelling a film</Label>
              </div>
              {fromFilm && (
                <div className="grid gap-3 sm:col-span-2 sm:grid-cols-[2fr_1fr_2fr]">
                  <Field label="Film"><Input value={film.title} onChange={(e) => setFilm({ ...film, title: e.target.value })} placeholder="Film title" /></Field>
                  <Field label="Year"><Input value={film.year} onChange={(e) => setFilm({ ...film, year: e.target.value })} placeholder="Year" inputMode="numeric" /></Field>
                  <Field label="Director"><Input value={film.director} onChange={(e) => setFilm({ ...film, director: e.target.value })} placeholder="Director" /></Field>
                  <p className="text-xs text-muted-foreground sm:col-span-3">The credit goes in the description. Narration must be your own words: no quoted or translated dialogue.</p>
                </div>
              )}
            </div>
          </Section>

          <Section n={3} title="Whose eyes?" description="The story only shows what this person sees or is told. They become the first cast member.">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Point-of-view character" hint="their name"><Input value={pov} onChange={(e) => setPov(e.target.value)} placeholder="e.g. the main character’s full name" /></Field>
              <Field label="Spoilers">
                <Select value={spoilers} onValueChange={setSpoilers}>
                  <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="full">Full story, ending included</SelectItem>
                    <SelectItem value="half">First half only: make them watch it</SelectItem>
                    <SelectItem value="none">No spoilers</SelectItem>
                  </SelectContent>
                </Select>
              </Field>
            </div>
          </Section>

          <Section n={4} title="Narrator" description="Press play to hear each voice. Free Microsoft voices; speed and pitch are in the editor.">
            <VoicePicker value={chosenVoice} onChange={setVoice} sample={logline || undefined} />
            <Field label="Speed" className="w-40">
              <Select value={rate ?? g?.rate ?? "+0%"} onValueChange={setRate}>
                <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>{RATES.map((r) => <SelectItem key={r} value={r}>{r === "+0%" ? "Normal" : r}</SelectItem>)}</SelectContent>
              </Select>
            </Field>
          </Section>

          <Section n={5} title="Make it yours" description="Starts from the genre's look. Everything here can be changed later in the editor's Story & look tab.">
            <Field label="Visual style" hint="added to every picture Flow draws">
              <Textarea className="min-h-16" value={style ?? g?.style ?? ""} onChange={(e) => setStyle(e.target.value)} />
            </Field>
            <div className="grid gap-4 sm:grid-cols-4">
              <Field label="Colour grade">
                <Select value={grade ?? g?.grade ?? "none"} onValueChange={setGrade}>
                  <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                  <SelectContent>{(options.data?.grades ?? ["cold-green", "warm", "none"]).map((x) => <SelectItem key={x} value={x}>{GRADE_NAMES[x] ?? x}</SelectItem>)}</SelectContent>
                </Select>
              </Field>
              <Field label={`Film grain · ${(grain ?? g?.grain ?? 0.3).toFixed(2)}`}>
                <Slider className="py-2.5" min={0} max={0.6} step={0.05} value={[grain ?? g?.grain ?? 0.3]} onValueChange={([v]) => setGrain(v)} />
              </Field>
              <Field label="Length" hint="minutes">
                <Input type="number" min={1} max={60} value={minutes} onChange={(e) => setMinutes(Number(e.target.value) || 9)} />
              </Field>
              <div className="flex items-center gap-2 pt-6">
                <Switch id="bars" checked={bars} onCheckedChange={setBars} />
                <Label htmlFor="bars">Cinema bars</Label>
              </div>
            </div>
            {(style !== undefined || grade || grain !== undefined) && (
              <Button variant="ghost" size="sm" onClick={() => { setStyle(undefined); setGrade(undefined); setGrain(undefined) }}>Back to the genre's look</Button>
            )}
          </Section>

          {path === "claude" && (
            <Section n={6} title="Claude writes it" description="Claude reads all of the above, asks you 3–6 questions, then writes the cast, places, scenes, narration and shots.">
              <Field label="Notes for Claude" hint="optional">
                <Textarea className="min-h-16" value={notes} onChange={(e) => setNotes(e.target.value)}
                  placeholder="e.g. focus on the hallway fight, end on the twist, keep the narrator cold and quiet" />
              </Field>
              <ClaudeWriter format="cinematic" ready={!!title.trim()} notReadyText="Give the story a title first (step 2)."
                build={() => {
                  const filmText = fromFilm && film.title ? `${film.title}${film.year ? ` (${film.year})` : ""}${film.director ? `, ${film.director}` : ""}` : undefined
                  return {
                    channel_id: channel?.id ?? null,
                    brief: {
                      title, subtitle, genre, pov, logline, spoilers, minutes, notes, voice: chosenVoice, rate: rate ?? g?.rate,
                      film: filmText ?? null,
                      look: { style: style?.trim() || g?.style, grade: grade ?? g?.grade, grain: grain ?? g?.grain, letterbox: bars ? "2.39" : null },
                    },
                    format_prompt: packPrompt({ title, genre, pov, logline, minutes, film: filmText }),
                  }
                }} />
            </Section>
          )}

          {path === "scratch" && <Section n={6} title="Script" description="Optional. Already have the narration? Paste it and the scenes are made for you.">
            {!showScript && !script ? (
              <Button variant="outline" onClick={() => setShowScript(true)}><ChevronDown /> Paste a script</Button>
            ) : (
              <>
                <p className="text-xs text-muted-foreground">
                  Start each scene with <code className="rounded bg-muted px-1">## Scene name</code>. Every other line is one thing the narrator says;
                  add <code className="rounded bg-muted px-1">[1.5]</code> at the end for a pause. Each scene gets one picture to describe; you can add more shots after.
                </p>
                <Textarea value={script} onChange={(e) => setScript(e.target.value)} className="min-h-48 font-mono text-sm"
                  placeholder={"## Cold open\nThe first thing the narrator says.\nA short line, then a pause. [1.5]\n\n## The next scene\n…"} />
                {script.trim() && (
                  <p className="text-xs text-muted-foreground">
                    {scenesFromScript(script, []).length} scenes · {script.replace(/^#.*$/gm, "").trim().split(/\s+/).filter(Boolean).length} words
                  </p>
                )}
              </>
            )}
            <p className="text-xs text-muted-foreground">No script yet? After creating, the editor's <b className="text-foreground">AI help &amp; JSON</b> tab copies a prompt for any AI chat to write it.</p>
          </Section>}

          <Section title="Accounts you'll need" description="Nothing is needed to write the story. These come in later.">
            <FlowConnect why="For drawing the pictures (step 2 and 3 of making the video). You can connect it now or when you get there." />
            <p className="text-xs text-muted-foreground">Narrator voices are free Microsoft voices: no account. Posting uses the channel's connected account (Channels page).</p>
          </Section>

          {path === "scratch" && (
            <FlowActionBar action={
              <Button size="lg" onClick={create} disabled={busy || !title.trim()}>
                {busy ? <Loader2 className="animate-spin" /> : <Sparkles />} Create story <ArrowRight />
              </Button>
            }>
              <div className="font-medium">{title.trim() || "Give the story a title (step 2)"}</div>
              <div className="text-xs text-muted-foreground">Next: the story editor, where you add the cast, places and scenes.</div>
            </FlowActionBar>
          )}
        </div>
      ) : (
        <div className="space-y-5">
          <Section n={1} title="Have an AI chat write it" description="Optional. Copies a prompt with the full pack format and your answers from “Write it here”.">
            <div className="flex flex-wrap items-end gap-3">
              <Field label="Story" className="min-w-56 flex-1"><Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Film name (year), from one character’s side" /></Field>
              <Field label="Point of view" className="w-40"><Input value={pov} onChange={(e) => setPov(e.target.value)} placeholder="Character name" /></Field>
              <Field label="Minutes" className="w-24"><Input type="number" min={3} max={20} value={minutes} onChange={(e) => setMinutes(Number(e.target.value) || 9)} /></Field>
              <Button variant="outline" onClick={copyPrompt}><Copy /> Copy prompt</Button>
            </div>
          </Section>
          <Section n={2} title="Paste the pack" description="A story with the same title as one you have updates it and keeps the pictures already drawn.">
            <Textarea value={text} onChange={(e) => setText(e.target.value)} placeholder="Paste the story JSON here…" className="min-h-64 font-mono text-xs" />
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="outline" onClick={() => fileRef.current?.click()} disabled={busy}><FileJson /> Choose .json file</Button>
              <input ref={fileRef} type="file" accept="application/json,.json" hidden
                onChange={async (e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) await importText(await f.text()) }} />
              <Button className="ml-auto" size="lg" onClick={() => importText(text)} disabled={busy || text.trim().length < 2}>
                {busy ? <Loader2 className="animate-spin" /> : <Upload />} Import
              </Button>
            </div>
          </Section>
        </div>
      )}
    </div>
  )
}

function PathCard({ active, onClick, icon: Icon, title, text }: { active: boolean; onClick: () => void; icon: typeof PenLine; title: string; text: string }) {
  return (
    <button type="button" onClick={onClick}
      className={cn("flex items-start gap-3 rounded-xl border p-4 text-left transition-colors hover:bg-accent", active && "border-primary bg-primary/5 ring-1 ring-primary")}>
      <div className={cn("flex size-10 shrink-0 items-center justify-center rounded-lg", active ? "bg-primary text-primary-foreground" : "bg-muted")}>
        <Icon className="size-5" />
      </div>
      <div>
        <div className="font-medium">{title}</div>
        <div className="text-sm text-muted-foreground">{text}</div>
      </div>
    </button>
  )
}

/** A numbered setup card — the same one the Lo-Fi and Explainer flows use. */
export function Section({ n, title, description, children }: { n?: number; title: string; description?: string; children: React.ReactNode }) {
  return <FlowSection n={n} title={title} description={description}>{children}</FlowSection>
}

export function Field({ label, hint, className, children }: { label: string; hint?: string; className?: string; children: React.ReactNode }) {
  return (
    <div className={cn("space-y-1.5", className)}>
      <Label>{label}{hint && <span className="font-normal text-muted-foreground"> · {hint}</span>}</Label>
      {children}
    </div>
  )
}
