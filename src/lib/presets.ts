import {
  Clapperboard,
  Headphones,
  Presentation,
  type LucideIcon,
} from "lucide-react"
import type { AspectRatio, CaptionStyle, Platform, VideoStatus } from "@/types"

export interface Niche {
  id: string
  name: string
  description: string
  icon: LucideIcon
  /** Tailwind gradient classes used for previews and accents. */
  gradient: string
  defaultVoiceId: string
  defaultMusicId: string
  hooks: string[]
  sampleTopics: string[]
  /**
   * How the video is made. `explainer` and `music-mix` render on the backend and have
   * their own create flows; `narrated` is the short-video script editor (no render yet).
   */
  kind?: "narrated" | "music-mix" | "explainer" | "cinematic"
  /** Partly built format: shown with the main formats with a "Planned" badge (cinematic: keyframes only so far). */
  planned?: boolean
}

export const NICHES: Niche[] = [
  {
    id: "explainer",
    name: "Explainer",
    description: "“Every ___ Explained” videos: script in → voice, pictures, 16:9 video, shorts and thumbnail.",
    icon: Presentation,
    gradient: "from-sky-500 to-indigo-600",
    defaultVoiceId: "narrator",
    defaultMusicId: "none",
    hooks: ["Every ___ explained in 10 minutes."],
    sampleTopics: ["Every movie that will destroy you", "Every planet explained"],
    kind: "explainer",
  },
  {
    id: "lofi",
    name: "Lo-Fi Music",
    description: "Long-form YouTube mixes built around a mood.",
    icon: Headphones,
    gradient: "from-[#5b4b8a] to-[#e8a87c]",
    defaultVoiceId: "none",
    defaultMusicId: "none",
    hooks: ["lofi beats to study & relax to"],
    sampleTopics: ["Study / Focus", "Rainy Day", "Sleep", "Cozy Winter"],
    kind: "music-mix",
  },
  {
    id: "cinematic",
    name: "Cinematic Storytelling",
    description:
      "One story told like a film, from inside one character's head: script → scene plan → AI video clips → narration → edit. For horror, mystery, psychological and movie stories, and Reddit stories.",
    icon: Clapperboard,
    gradient: "from-neutral-900 via-stone-800 to-emerald-950",
    defaultVoiceId: "deep-male",
    defaultMusicId: "dark-ambient",
    hooks: ["He had solved every case by finding the reason. This one didn't have one."],
    sampleTopics: ["Cure (1997) through Detective Takabe's eyes", "A Reddit story told as a short film", "An unsolved case, from the detective's side"],
    kind: "cinematic",
    
  },
]

export const nicheById = (id: string) => NICHES.find((n) => n.id === id) ?? NICHES[0]

/** Formats with a full render pipeline on the backend. */
export const isRenderable = (n: Niche) => n.kind === "explainer" || n.kind === "music-mix" || n.kind === "cinematic"

/** Formats shown in the main "Formats" section: renderable ones and planned ones. */
export const isMainFormat = (n: Niche) => isRenderable(n) || !!n.planned

/** Where "create a video in this format" starts. */
export const createHref = (n: Niche) =>
  n.kind === "cinematic" ? "/cinematic/new" : n.kind === "explainer" ? "/explainers?new=1" : n.kind === "music-mix" ? "/create/lofi" : `/create?niche=${n.id}`

export const VOICES = [
  { id: "deep-male", name: "Deep Male", tone: "Authoritative" },
  { id: "calm-female", name: "Calm Female", tone: "Warm" },
  { id: "narrator", name: "Documentary Narrator", tone: "Cinematic" },
  { id: "energetic", name: "Energetic", tone: "Upbeat" },
  { id: "whisper", name: "Whisper", tone: "Eerie" },
]

export const MUSIC = [
  { id: "none", name: "No music" },
  { id: "epic", name: "Epic Orchestral" },
  { id: "lofi", name: "Lo-fi Chill" },
  { id: "dark-ambient", name: "Dark Ambient" },
  { id: "cinematic", name: "Cinematic Piano" },
  { id: "upbeat", name: "Upbeat Pop" },
  { id: "synthwave", name: "Synthwave" },
]

export const CAPTION_STYLES: { id: CaptionStyle; name: string }[] = [
  { id: "bold-pop", name: "Bold Pop" },
  { id: "karaoke", name: "Karaoke Highlight" },
  { id: "minimal", name: "Minimal" },
  { id: "none", name: "No captions" },
]

export const PLATFORMS: Record<Platform, { name: string; aspect: AspectRatio; maxSec: number }> = {
  tiktok: { name: "TikTok", aspect: "9:16", maxSec: 600 },
  "youtube-shorts": { name: "YouTube Shorts", aspect: "9:16", maxSec: 180 },
  youtube: { name: "YouTube", aspect: "16:9", maxSec: 43200 },
}

export const STATUS_META: Record<VideoStatus, { label: string; className: string }> = {
  idea: { label: "Idea", className: "bg-slate-500/15 text-slate-600 dark:text-slate-300" },
  scripting: { label: "Scripting", className: "bg-sky-500/15 text-sky-600 dark:text-sky-300" },
  editing: { label: "Editing", className: "bg-violet-500/15 text-violet-600 dark:text-violet-300" },
  rendering: { label: "Rendering", className: "bg-amber-500/15 text-amber-600 dark:text-amber-300" },
  ready: { label: "Ready", className: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-300" },
  scheduled: { label: "Scheduled", className: "bg-indigo-500/15 text-indigo-600 dark:text-indigo-300" },
  published: { label: "Published", className: "bg-green-600/15 text-green-700 dark:text-green-300" },
}

export const PIPELINE: VideoStatus[] = ["idea", "scripting", "editing", "rendering", "ready", "scheduled", "published"]
