import type { LoopAnimation, MixSettings, MixTrack, VideoProject, Visualizer } from "@/types"
import { uid } from "@/lib/generator"

export interface Mood {
  id: string
  name: string
  emoji: string
  tagline: string
  /** Gradient stops for the scene background (top → bottom). */
  colors: [string, string, string]
  bpm: [number, number]
  instruments: string[]
  defaultAmbience: string
  defaultScene: string
  defaultAnimation: LoopAnimation
  titleTemplates: string[]
  trackWords: [string[], string[]]
  tags: string[]
}

export const MOODS: Mood[] = [
  {
    id: "study",
    name: "Study / Focus",
    emoji: "📚",
    tagline: "Steady beats to keep you in the zone",
    colors: ["#2b2d5c", "#5b4b8a", "#e8a87c"],
    bpm: [70, 85],
    instruments: ["Rhodes", "soft kick", "vinyl"],
    defaultAmbience: "vinyl",
    defaultScene: "desk-window",
    defaultAnimation: "dust",
    titleTemplates: ["lofi beats to study & focus to 📚", "deep focus lofi — {h} of calm study beats", "study session ✏️ lofi hip hop mix"],
    trackWords: [["Late", "Quiet", "Paper", "Margin", "Soft", "Pencil", "Library"], ["Notes", "Hours", "Thoughts", "Pages", "Light", "Desk", "Chapters"]],
    tags: ["lofi", "study music", "focus music", "lofi hip hop", "beats to study to"],
  },
  {
    id: "rainy",
    name: "Rainy Day",
    emoji: "🌧️",
    tagline: "Rain on the window, warm tea inside",
    colors: ["#1f2a3a", "#3d5a73", "#8aa6b8"],
    bpm: [65, 80],
    instruments: ["piano", "brushed drums", "rain"],
    defaultAmbience: "rain",
    defaultScene: "city-window",
    defaultAnimation: "rain",
    titleTemplates: ["rainy day lofi 🌧️ beats to relax", "it's raining outside… lofi mix", "rain & lofi — {h} to chill"],
    trackWords: [["Grey", "Puddle", "Window", "Drizzle", "Umbrella", "Foggy", "Wet"], ["Streets", "Glass", "Afternoon", "Reflections", "Tea", "Clouds", "Rooftops"]],
    tags: ["rainy lofi", "rain sounds", "lofi rain", "chill beats", "relaxing music"],
  },
  {
    id: "sleep",
    name: "Sleep",
    emoji: "🌙",
    tagline: "Slow, dreamy, no surprises",
    colors: ["#0b1026", "#1c2550", "#3b3f7a"],
    bpm: [55, 70],
    instruments: ["pads", "music box", "soft keys"],
    defaultAmbience: "night",
    defaultScene: "bedroom-moon",
    defaultAnimation: "stars",
    titleTemplates: ["sleepy lofi 🌙 music to fall asleep to", "{h} of dreamy lofi for sleep", "night lofi — drift off 💤"],
    trackWords: [["Moon", "Dream", "Slow", "Velvet", "Starlit", "Hush", "Sleepy"], ["Drift", "Pillow", "Lullaby", "Tide", "Night", "Clouds", "Whispers"]],
    tags: ["sleep music", "lofi sleep", "relaxing", "calm music", "night lofi"],
  },
  {
    id: "cozy",
    name: "Cozy Winter",
    emoji: "☕",
    tagline: "Fireplace, blankets, snow outside",
    colors: ["#2d1b2e", "#6b3a3a", "#e0a96d"],
    bpm: [68, 82],
    instruments: ["jazz guitar", "upright bass", "crackle"],
    defaultAmbience: "fireplace",
    defaultScene: "cabin",
    defaultAnimation: "snow",
    titleTemplates: ["cozy winter lofi ☕❄️", "snowy cabin lofi — {h} of warm beats", "winter vibes lofi mix ❄️"],
    trackWords: [["Warm", "Snowy", "Cocoa", "Wool", "Ember", "Frosted", "Pine"], ["Mornings", "Cabin", "Blanket", "Fireplace", "Mittens", "Evenings", "Lights"]],
    tags: ["cozy lofi", "winter lofi", "christmas lofi", "jazzy lofi", "chill beats"],
  },
  {
    id: "cafe",
    name: "Café Jazz",
    emoji: "🥐",
    tagline: "Jazzy chords and coffee shop chatter",
    colors: ["#3a2618", "#7a5230", "#d9b38c"],
    bpm: [80, 95],
    instruments: ["jazz piano", "sax", "brush snare"],
    defaultAmbience: "cafe",
    defaultScene: "coffee-shop",
    defaultAnimation: "none",
    titleTemplates: ["coffee shop lofi ☕ jazzy beats", "café jazz lofi — {h} for work", "jazzy lofi to start your morning ☀️"],
    trackWords: [["Espresso", "Morning", "Croissant", "Latte", "Corner", "Golden", "Sunday"], ["Café", "Table", "Jazz", "Steam", "Window", "Brew", "Chatter"]],
    tags: ["jazz lofi", "coffee shop music", "cafe music", "jazzhop", "work music"],
  },
  {
    id: "melancholy",
    name: "Melancholy",
    emoji: "🥀",
    tagline: "Sad chords for late-night feelings",
    colors: ["#1b1b2f", "#3a2d4f", "#7a5c8a"],
    bpm: [60, 75],
    instruments: ["detuned piano", "tape warble", "soft guitar"],
    defaultAmbience: "rain",
    defaultScene: "night-street",
    defaultAnimation: "rain",
    titleTemplates: ["sad lofi 🥀 for when you miss someone", "melancholy lofi — {h} of late night feels", "lonely nights lofi mix"],
    trackWords: [["Faded", "Lonely", "Last", "Empty", "Broken", "Distant", "Blue"], ["Memories", "Letters", "Goodbye", "Rooms", "Echoes", "Polaroids", "Streetlights"]],
    tags: ["sad lofi", "melancholy", "lofi sad", "emotional music", "late night"],
  },
  {
    id: "sunset",
    name: "Summer Sunset",
    emoji: "🌅",
    tagline: "Warm, nostalgic, golden hour",
    colors: ["#3b1f4a", "#d0576b", "#f6b26b"],
    bpm: [78, 92],
    instruments: ["chorus guitar", "synth bass", "shaker"],
    defaultAmbience: "waves",
    defaultScene: "beach-rooftop",
    defaultAnimation: "fireflies",
    titleTemplates: ["summer lofi 🌅 golden hour beats", "sunset drive lofi — {h} of good vibes", "chill summer lofi mix 🌴"],
    trackWords: [["Golden", "Salty", "Coastal", "Orange", "Endless", "Warm", "Neon"], ["Hour", "Breeze", "Waves", "Skies", "Summer", "Drive", "Postcards"]],
    tags: ["summer lofi", "sunset lofi", "chill vibes", "lofi beach", "good vibes"],
  },
  {
    id: "midnight",
    name: "Midnight City",
    emoji: "🌃",
    tagline: "Neon streets and synthy beats",
    colors: ["#0d0221", "#261447", "#ff3864"],
    bpm: [80, 95],
    instruments: ["analog synth", "808", "tape"],
    defaultAmbience: "city",
    defaultScene: "night-street",
    defaultAnimation: "none",
    titleTemplates: ["midnight city lofi 🌃 synth beats", "night drive lofi — {h} of neon vibes", "tokyo nights lofi mix 🏙️"],
    trackWords: [["Neon", "Midnight", "Electric", "Chrome", "After", "Static", "Violet"], ["Avenue", "Signals", "Skyline", "Hours", "Subway", "Glow", "Traffic"]],
    tags: ["synthwave lofi", "night lofi", "city pop", "chillwave", "night drive"],
  },
]

export const moodById = (id: string) => MOODS.find((m) => m.id === id) ?? MOODS[0]

export const AMBIENCES = [
  { id: "none", name: "None" },
  { id: "vinyl", name: "Vinyl crackle" },
  { id: "rain", name: "Rain on window" },
  { id: "fireplace", name: "Fireplace" },
  { id: "cafe", name: "Café chatter" },
  { id: "waves", name: "Ocean waves" },
  { id: "night", name: "Night crickets" },
  { id: "city", name: "City traffic" },
]

export const SCENES = [
  { id: "desk-window", name: "Desk by the window", prompt: "anime-style girl studying at a desk by a window, warm lamp, plants, books, lofi illustration" },
  { id: "city-window", name: "Rainy city window", prompt: "cozy room looking out a rain-streaked window over a city at dusk, lofi illustration" },
  { id: "bedroom-moon", name: "Moonlit bedroom", prompt: "quiet bedroom at night, big moon outside window, cat sleeping on bed, soft blue light, lofi" },
  { id: "cabin", name: "Snowy cabin", prompt: "wooden cabin interior, fireplace, snow falling outside, mug of cocoa, warm light, lofi illustration" },
  { id: "coffee-shop", name: "Coffee shop", prompt: "small coffee shop corner, rain outside, barista, warm tones, anime lofi style" },
  { id: "night-street", name: "Night street", prompt: "empty city street at night, neon signs, wet pavement reflections, lofi anime" },
  { id: "beach-rooftop", name: "Sunset rooftop", prompt: "rooftop at golden hour overlooking the sea, string lights, palm trees, lofi illustration" },
]

export const ANIMATIONS: { id: LoopAnimation; name: string }[] = [
  { id: "rain", name: "Rain" },
  { id: "snow", name: "Snow" },
  { id: "stars", name: "Twinkling stars" },
  { id: "fireflies", name: "Fireflies" },
  { id: "dust", name: "Floating dust" },
  { id: "none", name: "Still" },
]

export const VISUALIZERS: { id: Visualizer; name: string }[] = [
  { id: "bars", name: "Spectrum bars" },
  { id: "wave", name: "Waveform" },
  { id: "none", name: "None" },
]

export const MIX_LENGTHS = [
  { minutes: 30, label: "30 min" },
  { minutes: 60, label: "1 hour" },
  { minutes: 120, label: "2 hours" },
  { minutes: 180, label: "3 hours" },
]

const pick = <T,>(arr: T[]) => arr[Math.floor(Math.random() * arr.length)]
const rand = (min: number, max: number) => Math.round(min + Math.random() * (max - min))

/**
 * Placeholder tracklist generator. Swap for a real music source
 * (AI music API, your own library, or a licensed pack) — it only needs to
 * return MixTrack[].
 */
export function generateTracklist(moodId: string, minutes: number): MixTrack[] {
  const mood = moodById(moodId)
  const tracks: MixTrack[] = []
  const used = new Set<string>()
  let total = 0
  while (total < minutes * 60) {
    let title = ""
    for (let i = 0; i < 10 && (!title || used.has(title)); i++) title = `${pick(mood.trackWords[0])} ${pick(mood.trackWords[1])}`
    used.add(title)
    const durationSec = rand(120, 210)
    tracks.push({ id: uid(), title, durationSec, bpm: rand(mood.bpm[0], mood.bpm[1]), source: "ai" })
    total += durationSec
  }
  return tracks
}

export const mixDuration = (tracks: MixTrack[]) => tracks.reduce((s, t) => s + t.durationSec, 0)

export const timestamp = (sec: number) => {
  const h = Math.floor(sec / 3600)
  const m = Math.floor((sec % 3600) / 60)
  const s = Math.floor(sec % 60)
  const mm = String(m).padStart(h ? 2 : 1, "0")
  return h ? `${h}:${mm}:${String(s).padStart(2, "0")}` : `${mm}:${String(s).padStart(2, "0")}`
}

export const humanLength = (sec: number) => {
  const h = Math.floor(sec / 3600)
  const m = Math.round((sec % 3600) / 60)
  return h ? (m ? `${h}h ${m}m` : `${h} hour${h > 1 ? "s" : ""}`) : `${m} min`
}

export function generateTitle(moodId: string, totalSec: number) {
  const mood = moodById(moodId)
  // Round to a clean length for titles ("2 hours", not "2h 1m").
  const rounded = Math.max(1800, Math.round(totalSec / 1800) * 1800)
  return pick(mood.titleTemplates).replace("{h}", humanLength(rounded))
}

export function generateDescription(moodId: string, tracks: MixTrack[]) {
  const mood = moodById(moodId)
  let t = 0
  const lines = tracks.map((tr) => {
    const line = `${timestamp(t)} ${tr.title}`
    t += tr.durationSec
    return line
  })
  return [
    `${mood.emoji} ${mood.tagline}.`,
    "",
    `${humanLength(t)} of ${mood.name.toLowerCase()} lofi — ${mood.instruments.join(", ")}.`,
    "Put it on while you study, work, read or rest.",
    "",
    "🎧 Tracklist",
    ...lines,
    "",
    "🔔 Subscribe for a new mix every week.",
    "",
    mood.tags.map((x) => `#${x.replace(/\s+/g, "")}`).slice(0, 3).join(" "),
  ].join("\n")
}

export function newMixSettings(moodId: string, minutes: number): MixSettings {
  const mood = moodById(moodId)
  const tracks = generateTracklist(moodId, minutes)
  return {
    moodId,
    tracks,
    ambienceId: mood.defaultAmbience,
    ambienceVolume: 35,
    sceneId: mood.defaultScene,
    animation: mood.defaultAnimation,
    visualizer: "bars",
    showClock: false,
    description: generateDescription(moodId, tracks),
    tags: mood.tags,
  }
}

/** Duration of any project, narrated or mix. */
export function projectDuration(v: VideoProject) {
  if (v.kind === "music-mix" && v.mix) return mixDuration(v.mix.tracks)
  return v.scenes.reduce((s, x) => s + x.durationSec, 0)
}
