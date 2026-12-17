/** Cinematic Storytelling: the story.json shape the editor works on, plus presets and helpers. */

export type ShotKind = "video" | "still" | "black" | "title"

export interface StoryLine { say: string; hold_after?: number }

export interface StoryShot {
  id: string
  kind: ShotKind
  frame?: string
  keyframe?: string
  motion?: string
  move?: string
  fx?: string[]
  sfx?: string[]
  cue?: string
  text?: string
  dur?: number
  [k: string]: unknown
}

export interface StoryScene {
  id: string
  act?: number
  name?: string
  location?: string
  lines: StoryLine[]
  shots: StoryShot[]
  [k: string]: unknown
}

export interface StoryCast { id: string; ref: string; name?: string; role?: string; design: string; [k: string]: unknown }
export interface StoryPlace { id: string; desc?: string; ambience?: string | null; [k: string]: unknown }
export interface StoryShort { id: string; title: string; hook: string; from: string; to: string; end_card?: string; [k: string]: unknown }

export interface StoryFile {
  format: "cinematic"
  title: string
  subtitle?: string
  genre?: string
  film?: { title: string; year?: number | null; director?: string } | null
  spoilers?: string
  pov?: string | null
  channel_id?: string | null
  target_minutes?: number
  notes?: string
  voice?: { engine?: string; id?: string; rate?: string; pitch?: string }
  look?: { aspect?: string; letterbox?: string | null; grade?: string; grain?: number; style?: string }
  bible?: { logline?: string; pov_rule?: string; [k: string]: unknown }
  cast?: StoryCast[]
  locations?: StoryPlace[]
  music?: { rule?: string; end_card?: string }
  scenes: StoryScene[]
  shorts?: StoryShort[]
  thumbnail?: { keyframe?: string; text?: string; alt_text?: string }
  [k: string]: unknown
}

export const GENRES: { id: string; name: string; hint: string }[] = [
  { id: "horror", name: "Horror", hint: "Dread, shadows, a low drone" },
  { id: "mystery", name: "Mystery", hint: "Clues, reveals, careful framing" },
  { id: "psychological", name: "Psychological", hint: "A mind coming apart" },
  { id: "movie", name: "Movie story", hint: "Retell a film from one character's side" },
  { id: "reddit", name: "Reddit story", hint: "A first-person story, modern and real" },
]

/** Microsoft (edge) voices that suit narration. */
export const NARRATORS: { id: string; name: string; tone: string }[] = [
  { id: "en-US-AndrewNeural", name: "Andrew (US)", tone: "Warm, low, confiding" },
  { id: "en-US-ChristopherNeural", name: "Christopher (US)", tone: "Calm, serious" },
  { id: "en-US-GuyNeural", name: "Guy (US)", tone: "Clear storyteller" },
  { id: "en-US-EricNeural", name: "Eric (US)", tone: "Dry, matter-of-fact" },
  { id: "en-US-BrianNeural", name: "Brian (US)", tone: "Casual, close" },
  { id: "en-GB-RyanNeural", name: "Ryan (UK)", tone: "Measured British" },
  { id: "en-GB-ThomasNeural", name: "Thomas (UK)", tone: "Soft British" },
  { id: "en-US-AriaNeural", name: "Aria (US)", tone: "Bright, expressive" },
  { id: "en-US-EmmaNeural", name: "Emma (US)", tone: "Gentle, warm" },
  { id: "en-GB-SoniaNeural", name: "Sonia (UK)", tone: "Cool British" },
  { id: "id-ID-ArdiNeural", name: "Ardi (Indonesian)", tone: "Male, steady" },
  { id: "id-ID-GadisNeural", name: "Gadis (Indonesian)", tone: "Female, soft" },
]

export const RATES = ["-20%", "-15%", "-10%", "-5%", "+0%", "+5%", "+10%"]
export const PITCHES = ["-6Hz", "-4Hz", "-2Hz", "+0Hz", "+2Hz", "+4Hz"]

export const ACTS = ["Cold open", "Act 1", "Act 2", "Act 3", "Act 4", "Act 5", "Outro"]

export const SHOT_KINDS: { id: ShotKind; name: string; hint: string }[] = [
  { id: "video", name: "Moving", hint: "Something moves: Veo, effects or a web app animates the picture" },
  { id: "still", name: "Still", hint: "A picture with a slow camera move" },
  { id: "title", name: "Title card", hint: "Words on black" },
  { id: "black", name: "Black", hint: "A beat of darkness" },
]

/** Common camera framings; any text works. */
export const FRAMES = [
  "wide, static", "wide, high angle", "medium, eye level", "medium two-shot", "close-up", "extreme close-up",
  "over the shoulder", "low angle", "insert, detail", "POV", "silhouette, backlit",
]

export const GRADE_NAMES: Record<string, string> = { "cold-green": "Cold green", warm: "Warm", none: "None (as drawn)" }

/** What each free effect looks like, for the picker. */
export const FX_HINTS: Record<string, string> = {
  flicker: "Fluorescent / lamp flicker",
  flame: "Lighter or candle glow that breathes",
  "flame-out": "A flame dies, the frame goes dark",
  smoke: "Cigarette smoke drifting up",
  dust: "Dust motes in a light beam",
  sweep: "A torch or car light sweeps past",
  "shadow-sway": "A hanging shadow sways",
  "rain-shadow": "Rain running down the light",
  projector: "Projector beam and flutter",
  oldfilm: "Scratched old film",
}

export const slugId = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 24) || "person"
export const refFor = (id: string) => `REF-${id.toUpperCase().replace(/[^A-Z0-9]/g, "")}`

export function nextSceneId(scenes: StoryScene[]) {
  const n = Math.max(0, ...scenes.map((s) => Number(s.id.replace(/\D/g, "")) || 0)) + 1
  return `s${String(n).padStart(2, "0")}`
}

/** Shot ids stay stable once made (pictures are filed by id), so a new shot takes the next free number. */
export function nextShotId(scene: StoryScene) {
  const n = Math.max(0, ...scene.shots.map((s) => Number(s.id.split("-").pop()) || 0)) + 1
  return `${scene.id}-${String(n).padStart(2, "0")}`
}

export const wordCount = (st: StoryFile) => st.scenes.reduce((a, s) => a + s.lines.reduce((b, l) => b + (l.say.trim() ? l.say.trim().split(/\s+/).length : 0), 0), 0)
/** About 140 words a minute at the slow narration rate, plus the silent shots. */
export const estMinutes = (st: StoryFile) => wordCount(st) / 140

/** A prompt to paste into an AI chat that writes the whole story pack for import. */
export function packPrompt(f: { title: string; genre: string; pov: string; film?: string; logline?: string; minutes?: number }) {
  const genre = GENRES.find((g) => g.id === f.genre)?.name ?? f.genre
  return `Write a Cinematic Storytelling pack as ONE JSON object (no commentary) for my video app.

Story: ${f.title}${f.film ? `\nSource film: ${f.film} (retell it in original words; never quote or translate its dialogue)` : ""}
Genre: ${genre}
Point of view: ${f.pov || "one main character"} — we only see what they see or are told.
Narration: FIRST PERSON, told by ${f.pov || "that character"} as "I", from the first line to the last.
${POV_RULES}
${f.logline ? `Logline: ${f.logline}\n` : ""}Length: about ${f.minutes ?? 9} minutes of narration (about ${Math.round((f.minutes ?? 9) * 140)} words).

Shape:
{
  "format": "cinematic", "version": 1,
  "title": "…", "subtitle": "…", "genre": "${f.genre}",
  "film": { "title": "…", "year": 1997, "director": "…" } | null,
  "voice": { "engine": "edge", "id": "en-US-AndrewNeural", "rate": "-10%", "pitch": "+0Hz" },
  "look": { "aspect": "16:9", "letterbox": "2.39", "grade": "cold-green" | "warm" | "none", "grain": 0.3,
            "style": "one line of visual style added to every picture" },
  "bible": { "logline": "…", "pov_rule": "Told by … in the first person (\"I\") from start to finish. …" },
  "cast": [ { "id": "takabe", "ref": "REF-TAKABE", "name": "Takabe", "role": "…",
              "design": "an ORIGINAL look: age, face, hair, clothes, posture (never an actor's likeness)" } ],
  "locations": [ { "id": "hotel", "desc": "…", "ambience": one of BEDS or null } ],
  "music": { "rule": "…", "end_card": "sparse piano, 3 notes, repeat" },
  "scenes": [ {
    "id": "s01", "act": 0-6 (0 cold open, 1-5 acts, 6 outro), "name": "…", "location": "hotel",
    "lines": [ { "say": "one or two sentences of narration", "hold_after": 1.0 } ],
    "shots": [ {
      "id": "s01-01", "kind": "video" | "still" | "title" | "black",
      "frame": "camera framing, e.g. wide, static",
      "keyframe": "what the picture shows; name cast as REF-X",
      "motion": "video only: the small movement in the shot",
      "move": "still only: push-in slow | push-out slow | drift left | drift right | drift up | drift down | none",
      "fx": [ optional free effects: ${Object.keys(FX_HINTS).join(", ")} ],
      "sfx": [ optional sound names from BEDS or HITS ],
      "cue": "a word from this scene's narration where the shot cuts in",
      "text": "title cards only", "dur": 6
    } ]
  } ],
  "shorts": [ { "id": "short-1", "title": "…", "hook": "first line on screen", "from": "s02", "to": "s03", "end_card": "The full story is on the channel." } ],
  "thumbnail": { "keyframe": "…", "text": "TWO WORDS" }
}

BEDS: footsteps-corridor, rain-window, office-hum, fridge-hum, room-tone-low, waves-far, hospital-hum, drip-wind, diner-murmur, clock-room, washer-spin-empty, film-projector, phonograph-crackle, drone-low, flame-breath, cutlery
HITS: lighter-click, lid-close, phone-ring-far, chair-scrape, punch-muffled, water-spill, drone-rise, stinger-hit, gunshot-room, tinnitus, knife-lift

Rules: 3-4 shots per scene, 5-8 s each; violence implied, never shown; narration in present tense, short sentences, room for silence.
Before you answer, read every "say" line again: any line that calls the narrator by name or "he"/"she" gets rewritten as "I".`
}

/** How a POV narration must sound; part of every pack prompt. */
export const POV_RULES = `First-person rules for every "say" line:
- The narrator is "I" / "me" / "my" in every scene, the cold open and the outro included. Never switch to third person.
- Never call the narrator by name and never describe them from outside ("he walks in", "her hands shake" → "I walk in", "my hands shake"). Other characters may say the narrator's name in quoted speech.
- Tell it from inside: what I see, hear, smell and feel, and what I think in the moment. Inner thoughts, not a summary of events.
- I only know what I see or am told. No scenes I'm not in, no other people's thoughts.
- Short lines that build tension. Leave room for silence.`

/** "s03-02" -> "Scene 3 (The hotel), shot 2"; "REF-OH" -> "Oh Dae-su"; for to-do lists people read. */
export function friendlyWhere(
  where: string,
  st: { scenes: { id: string; name?: string | null }[]; cast?: { ref: string; name?: string }[]; pictures?: { key: string; label: string }[] },
) {
  if (where.startsWith("REF-")) {
    const c = st.cast?.find((x) => x.ref === where)
    const p = st.pictures?.find((x) => x.key === where)
    return c?.name || p?.label?.replace(/ ?(character )?sheet$/i, "") || where.slice(4).toLowerCase().replace(/^./, (m) => m.toUpperCase())
  }
  const labels: Record<string, string> = { scenes: "Scenes:", narration: "Narration:", cast: "Cast:" }
  if (labels[where]) return labels[where]
  const m = where.match(/^(s\d+)(?:-(\d+))?$/)
  if (!m) return where
  const i = st.scenes.findIndex((s) => s.id === m[1])
  const sc = st.scenes[i]
  const scene = `Scene ${i >= 0 ? i + 1 : m[1]}${sc?.name ? ` (${sc.name})` : ""}`
  return m[2] ? `${scene}, shot ${Number(m[2])}` : scene
}

/**
 * The script view: all narration as plain text. "## Name" starts a scene, each other line is one narration line,
 * and a trailing "[1.5]" is the pause after it (seconds).
 */
export function scriptFromScenes(scenes: StoryScene[]) {
  return scenes.map((s) => [`## ${s.name || ACTS[s.act ?? 1] || s.id}`,
    ...s.lines.filter((l) => l.say.trim()).map((l) => `${l.say.trim()}${l.hold_after ? ` [${l.hold_after}]` : ""}`)].join("\n")).join("\n\n")
}

/**
 * Apply a script back onto the scenes. The nth "##" section updates the nth scene's name and narration and keeps its
 * shots, place and part; extra sections become new scenes with one still shot to describe. Returns the new list.
 */
export function scenesFromScript(text: string, scenes: StoryScene[]): StoryScene[] {
  const sections: { name: string; lines: StoryLine[] }[] = []
  for (const raw of text.split("\n")) {
    const line = raw.trim()
    if (line.startsWith("#")) { sections.push({ name: line.replace(/^#+\s*/, ""), lines: [] }); continue }
    if (!line) continue
    if (!sections.length) sections.push({ name: "", lines: [] })
    const m = line.match(/^(.*?)\s*\[(\d+(?:\.\d+)?)s?\]$/)
    sections.at(-1)!.lines.push(m ? { say: m[1], hold_after: Number(m[2]) } : { say: line })
  }
  const out: StoryScene[] = []
  sections.forEach((sec, i) => {
    const old = scenes[i]
    if (old) { out.push({ ...old, name: sec.name || old.name, lines: sec.lines }); return }
    const prev = out.at(-1)
    const id = nextSceneId([...scenes, ...out])
    out.push({ id, act: prev?.act ?? 1, name: sec.name, location: prev?.location, lines: sec.lines,
      shots: [{ id: `${id}-01`, kind: "still", frame: "wide, static", keyframe: "", move: "push-in slow", dur: 6 }] })
  })
  return out
}
