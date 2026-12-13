export type Platform = "tiktok" | "youtube" | "youtube-shorts"

export type AspectRatio = "9:16" | "16:9"

export type VideoStatus =
  | "idea"
  | "scripting"
  | "editing"
  | "rendering"
  | "ready"
  | "scheduled"
  | "published"

export type CaptionStyle = "bold-pop" | "karaoke" | "minimal" | "none"

export interface Scene {
  id: string
  narration: string
  visualPrompt: string
  durationSec: number
}

export type VideoKind = "narrated" | "music-mix"

export interface MixTrack {
  id: string
  title: string
  durationSec: number
  bpm: number
  /** Where the audio comes from: built-in synth ("ai"), a library song, or a licensed pack. */
  source: "ai" | "library" | "licensed"
  /** Real song from the track library (Flow Music, upload). */
  libraryTrackId?: string
  audioUrl?: string
}

export type LoopAnimation = "rain" | "snow" | "stars" | "fireflies" | "dust" | "none"
export type Visualizer = "bars" | "wave" | "none"

export interface MixSettings {
  moodId: string
  tracks: MixTrack[]
  ambienceId: string
  ambienceVolume: number
  sceneId: string
  animation: LoopAnimation
  visualizer: Visualizer
  showClock: boolean
  /** Generated/edited YouTube metadata. */
  description: string
  tags: string[]
  /** Background image chosen from the project's assets (Flow, upload…). */
  imageAssetId?: string
  imageUrl?: string
  /** Real render produced by the backend. */
  render?: MixRender
}

export interface MixRender {
  jobId: string
  videoUrl?: string
  thumbnailUrl?: string
  audioUrl?: string
  durationSec?: number
  renderedAt?: string
  error?: string
  contentId?: string
}

export interface VideoProject {
  id: string
  /** Narrated faceless short vs. long-form music mix. Missing = narrated. */
  kind?: VideoKind
  mix?: MixSettings
  /** Channel this video is made for (backend channel id). */
  channelId?: string
  title: string
  nicheId: string
  topic: string
  aspectRatio: AspectRatio
  platforms: Platform[]
  status: VideoStatus
  hook: string
  scenes: Scene[]
  voiceId: string
  musicId: string
  captionStyle: CaptionStyle
  renderProgress: number
  scheduledAt?: string
  publishedAt?: string
  createdAt: string
  updatedAt: string
  stats?: { views: number; likes: number }
}
