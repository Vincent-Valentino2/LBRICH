/**
 * LBRich API client (FastAPI backend, proxied by Vite at /api and /media).
 * Types mirror backend/app/schemas.py — regenerate with openapi-typescript
 * from http://localhost:8010/openapi.json when the API grows.
 */
import type { StoryFile } from "@/lib/cinematic"
import { useEffect, useState } from "react"

export interface ImageStyle {
  id: string
  name: string
  category: string
  prompt_template: string
  negative: string
  aspect_ratio: "16:9" | "9:16" | "1:1" | "4:3" | "3:4"
  builtin: boolean
}

export interface Asset {
  id: string
  project_id: string
  kind: "image" | "audio" | "loop" | "video" | "thumbnail"
  source: "flow" | "upload" | "local" | "synth" | "ffmpeg"
  path: string
  url: string
  prompt: string | null
  style_id: string | null
  width: number | null
  height: number | null
  duration_sec: number | null
  meta: Record<string, unknown>
  created_at: string
}

export interface Job {
  id: string
  project_id: string | null
  type: string
  status: "queued" | "running" | "done" | "failed" | "cancelled"
  progress: number
  message: string
  /** What the job was started with (e.g. an Explainer build's steps). */
  params?: Record<string, unknown>
  result: Record<string, unknown>
  error: string | null
  queue?: string
  cancel_requested?: boolean
  created_at?: string
  updated_at?: string
}

/** Can Flow jobs work right now? The Flow Chrome, LBRich's control of it, sign-in, what's running, recent errors. */
export interface FlowHealth {
  chrome_running: boolean
  chrome_version: string | null
  flow_tab_open: boolean
  control_ok: boolean | null
  control_error: string | null
  signed_in: boolean | null
  busy: boolean
  running_job: { id: string; type: string; message: string; progress: number } | null
  recent_errors: { at: string; kind: string; text: string }[]
}

export interface CinematicPicture {
  key: string
  group: "sheet" | "shot" | "thumbnail"
  label: string
  scene?: string
  kind?: "video" | "still"
  prompt: string
  refs: string[]
  url: string | null
  error: string | null
  stale: boolean
}

export interface CinematicShot {
  id: string
  kind: "video" | "still" | "black" | "title" | "card"
  frame?: string | null
  cue?: string | null
  motion?: string | null
  move?: string | null
  text?: string | null
  dur?: number | null
}

export interface CinematicCounts { total: number; done: number; failed: number; sheets_done: boolean }

export interface CinematicSummary {
  id: string; title: string; subtitle?: string | null; counts: CinematicCounts; cover: string | null
  genre?: string | null; scenes: number; shot_total: number; problems: number
  clip_counts: { total: number; done: number }; has_cut: boolean; has_final: boolean
}

export interface CinematicProblem { where: string; what: string }

export type ProjectFormat = "explainer" | "cinematic" | "lofi"

/** A Planner backlog idea. */
export interface Idea {
  id: string; title: string; format: ProjectFormat; notes: string; channel_id: string | null
  target_date: string | null; started: boolean; created_at: string
}
export type ProjectStage = "writing" | "pictures" | "making" | "ready" | "finished"

/** A project in the Bin: hidden everywhere until restored or deleted for good. */
export interface BinnedProject { id: string; format: ProjectFormat; title: string; cover: string | null; binned_at: string }
/** What "Delete forever" would remove. */
export interface DeletePreview {
  size_bytes: number
  videos: number
  published_kept: number
  scheduled: number
  running_job: { id: string; type: string; message: string } | null
}

/** One project of any format, for the shared Projects page and the Dashboard. */
export interface OverviewProject {
  id: string
  format: ProjectFormat
  title: string
  cover: string | null
  href: string
  channel_id: string | null
  stage: ProjectStage
  next: string
  progress: number
  updated: string
  /** Content.project_id of its finished videos. */
  content_project_id: string
  /** Set when the project has no editor (lo-fi): open this finished video in place. */
  open_content_id?: string
  outputs: { long: number; short: number; scheduled: number; published: number }
  meta: string
}

export interface CinematicOptions {
  genres: Record<string, { style: string; grade: string; voice: string; music: string; grain?: number; rate?: string }>
  effects: string[]
  beds: string[]
  hits: string[]
  grades: string[]
  moves: string[]
}

export interface CinematicNewInput {
  title: string; subtitle?: string; genre: string; pov?: string; logline?: string; spoilers?: string; voice?: string; channel_id?: string | null
  film?: { title: string; year?: number | null; director?: string } | null
  look?: { style?: string; grade?: string; grain?: number; letterbox?: string | null }
  rate?: string
  target_minutes?: number
}

export interface CinematicStory {
  id: string
  title: string
  subtitle?: string | null
  film?: { title: string; year: number; director: string } | null
  aspect: string
  genre?: string | null
  channel_id?: string | null
  problems: CinematicProblem[]
  shot_total: number
  scenes: { id: string; act: number | null; name: string | null; lines: string[]; shots: CinematicShot[] }[]
  pictures: CinematicPicture[]
  clips: Record<string, CinematicClip>
  clip_counts: { total: number; done: number; veo: number; fx: number; upload: number; fallback: number }
  /** The finished video, subtitles, shorts and thumbnail, once made. */
  final: {
    video_url: string
    srt_url: string | null
    thumbnail_url: string | null
    shorts: { id: string; title: string | null; url: string }[]
  } | null
  /** Narration + timeline + rough cut, once made. timing: shot id -> [start s, length s]. */
  cut: {
    duration: number
    voice: string | null
    rough_url: string | null
    narration_url: string | null
    timing: Record<string, [number, number]>
    scenes: Record<string, [number, number]>
  } | null
  counts: CinematicCounts
}

export interface CinematicClip {
  url: string | null
  source: "upload" | "effects" | "veo" | "push-in" | "push-in (Veo failed)" | null
  error: string | null
  veo_prompt: string | null
  fx: string[]
  /** How the next clip run would make it. */
  plan: "effects" | "veo" | "push-in"
}

export interface LibraryTrack {
  id: string
  mood_id: string
  title: string
  source: "flow_music" | "upload" | "synth"
  url: string
  duration_sec: number
  prompt: string | null
  favorite: boolean
  uses: number
  created_at: string
}

export type ContentStatus = "draft" | "ready" | "scheduled" | "published" | "archived"

export interface LofiMakeInput {
  mood_id: string
  mood_name: string
  theme: string
  palette_id: string
  format: "person" | "minimal" | "scenery"
  minutes: number
  bpm: number
  title: string
  thumb_text: string
  description: string
  tags: string[]
  ambience_id: string
  ambience_volume: number
  animation: string
  channel_id?: string | null
}

export interface SocialPost {
  platform: PlatformId
  status: "uploading" | "processing" | "draft" | "done" | "failed"
  job_id?: string
  url?: string | null
  external_id?: string | null
  error?: string | null
  at?: string
}

export interface SocialApps {
  tiktok: { configured: boolean; key: string; redirect_uri: string }
  meta: { configured: boolean; key: string; redirect_uri: string }
}

export interface MetaPage {
  id: string
  name: string
  picture?: string | null
  fans?: number | null
  instagram: { id: string; username?: string; picture?: string; followers?: number } | null
}

export interface Content {
  id: string
  project_id: string
  kind: string
  title: string
  description: string
  tags: string[]
  mood_id: string | null
  status: ContentStatus
  platforms: string[]
  duration_sec: number
  size_bytes: number
  tracklist: { title: string; start_sec: number; library_track_id?: string | null }[]
  scheduled_at: string | null
  published_at: string | null
  published_url: string | null
  notes: string
  created_at: string
  updated_at: string
  video_url: string | null
  thumbnail_url: string | null
  audio_url: string | null
  youtube_video_id: string | null
  youtube_privacy: string | null
  upload_status: "uploading" | "done" | "failed" | "rejected" | null
  upload_job_id: string | null
  upload_error: string | null
  upload_warning: string | null
  uploaded_at: string | null
  channel_id: string | null
  thumbnail_spec: ThumbSpec | null
  deleted_at?: string | null
  /** Posts to TikTok / Facebook / Instagram accounts, keyed by channel id. */
  posts?: Record<string, SocialPost> | null
  /** Where a scheduled video stands on its way out (uploads happen on their own for signed-in YouTube channels). */
  publish?: PublishState | null
}

export type PublishStateId = "none" | "queued" | "uploading" | "uploaded" | "needs_signin" | "no_channel" | "manual" | "too_late" | "failed" | "published"
export interface PublishState { state: PublishStateId; label: string; problem: string | null; fix: "sign_in" | "pick_channel" | "retry" | "reschedule" | null }

export type PlatformId = "youtube" | "youtube_shorts" | "tiktok" | "instagram" | "facebook"

export interface PlatformInfo {
  name: string
  aspect: "16:9" | "9:16"
  upload: boolean
  max_title: number
  note: string
}

export interface ChannelInput {
  platform: PlatformId
  /** Brand this account belongs to; a new channel without one gets its own brand. */
  brand_id?: string | null
  name: string
  niche_id: string
  color: string
  image_style_id: string | null
  mood_ids: string[]
  visual: { animation?: string; ambience_id?: string; ambience_volume?: number }
  title_template: string
  description_footer: string
  default_tags: string[]
  default_privacy: "private" | "unlisted" | "public"
  notify_subscribers: boolean
}

export interface BrandInput {
  name: string
  niche_id: string
  color: string
  /** Every format the brand makes, main one first. */
  formats?: string[]
  /** Posting goal per week. */
  goal?: { long?: number; short?: number }
}

/** What a brand needs right now (GET /api/brands/summary). */
export interface BrandSummary {
  ready: number
  scheduled_week: number
  scheduled_total: number
  published_30d: number
  next: { id: string; title: string; when: string; short: boolean; thumbnail_url: string | null; publish: PublishState } | null
  in_progress: Pick<OverviewProject, "id" | "format" | "title" | "href" | "stage" | "next" | "progress" | "cover">[]
  in_progress_total: number
  problems: { channel_id: string; platform: PlatformId; kind: "sign_in" | "error"; message: string; fix: string }[]
  stuck: number
  goal: { long?: number; short?: number }
  week: { long: number; short: number; start: string; end: string }
}

/** One identity publishing on several platforms; each platform account is a Channel. */
export interface Brand extends BrandInput {
  id: string
  created_at: string
  channels: Channel[]
}

export interface Channel extends ChannelInput {
  id: string
  connected: boolean
  external_id: string | null
  external_title: string | null
  avatar_url: string | null
  stats: { subscribers?: string; videos?: string; error?: string }
  can_upload: boolean
  content_count: number
  created_at: string
}

export type ThumbLayout = "classic" | "center" | "band" | "big-number" | "split" | "minimal" | "item"

export interface ThumbSpec {
  source: { kind: "asset" | "frame"; asset_id?: string | null; t?: number | null } | null
  zoom: number
  focus_x: number
  focus_y: number
  brightness: number
  contrast: number
  saturation: number
  blur: number
  vignette: number
  layout: ThumbLayout
  font: string
  headline: string
  headline_size: number
  headline_color: string
  uppercase: boolean
  subtitle: string
  subtitle_size: number
  subtitle_color: string
  badge: string
  badge_color: string
  accent: string
  stroke: number
  shadow: boolean
  overlay_strength: number
}

export interface ThumbSourceItem {
  kind: "asset" | "frame"
  asset_id?: string
  t?: number
  url: string
  label: string
}

export type SeriesKey = "views" | "watch_minutes" | "likes" | "comments" | "shares" | "subs_net"
export type Kpis = Record<SeriesKey, { value: number; prev: number; change: number | null }>
export type SeriesRow = { day: string } & Record<SeriesKey, number>

export interface VideoStatsRow {
  id: string
  channel_id: string
  platform: PlatformId
  title: string
  url: string | null
  thumbnail_url: string | null
  published_at: string | null
  content_id: string | null
  lifetime: { views: number; likes: number; comments: number; shares: number }
  range_views: number
  range_watch_minutes: number
  exact: boolean
  spark: number[]
  source: "api" | "manual"
}

export interface ChannelStatsRow {
  id: string
  name: string
  platform: PlatformId
  color: string
  avatar_url: string | null
  niche_id: string
  connected: boolean
  subscribers: number | null
  lifetime_views: number | null
  synced_at: string | null
  has_analytics: boolean
  analytics_error?: string
  manual: boolean
  exact: boolean
  kpis: Kpis
  spark: number[]
  video_count: number
}

export interface AnalyticsOverview {
  range: { start: string; end: string; days: number }
  kpis: Kpis
  subscribers: number
  published: number
  series: SeriesRow[]
  channels: ChannelStatsRow[]
  platforms: { platform: PlatformId; channels: number; views: number; subscribers: number }[]
  top_videos: VideoStatsRow[]
  estimated: boolean
}

export interface ChannelAnalytics extends ChannelStatsRow {
  series: SeriesRow[]
  videos: VideoStatsRow[]
  range: { start: string; end: string; days: number }
}

export interface VideoAnalytics extends VideoStatsRow {
  duration_sec: number | null
  kpis: Kpis
  series: SeriesRow[]
  avg_view_sec: number | null
  avg_view_pct: number | null
  channel: { id: string; name: string; platform: PlatformId; color: string } | null
  range: { start: string; end: string; days: number }
  history: { at: string; views: number | null; likes: number | null; comments: number | null; shares: number | null; source: string }[]
}

export interface ChannelYouTubeDetails {
  id: string
  title: string
  handle: string | null
  avatar: string | null
  description: string
  keywords: string
  country: string | null
  default_language: string | null
  unsubscribed_trailer: string | null
  banner_url: string | null
  localizations: Record<string, { title: string; description: string }>
  made_for_kids: boolean | null
  long_uploads: "allowed" | "eligible" | "disallowed" | "longUploadsUnspecified" | null
  studio: { profile: string; branding: string; details: string; verify: string }
  can_manage: boolean
  banner_spec: BannerSpec | null
}

export interface BannerSpec {
  source: { kind: "asset"; asset_id?: string | null } | null
  zoom: number
  focus_x: number
  focus_y: number
  brightness: number
  contrast: number
  saturation: number
  blur: number
  layout: "center" | "left" | "minimal"
  font: string
  headline: string
  headline_size: number
  headline_color: string
  uppercase: boolean
  subtitle: string
  subtitle_size: number
  subtitle_color: string
  accent: string
  overlay_strength: number
  shadow: boolean
  stroke: number
}

export interface ExplainerStatus {
  blockers: string[]
  ready?: boolean
  items?: number
  icons?: number
  /** Items that get an icon (fewer than all when icons are off or only for some). */
  icons_wanted?: number
  images?: number
  images_missing?: string[]
  voice?: boolean
  voice_current?: boolean
  voices?: Record<string, { made: boolean; current: boolean; missing_lines: string[] }>
  [k: string]: unknown
}

export interface ExplainerSummary {
  id: string
  title: string
  title_id: string | null
  updated: string
  items: number
  beats: number
  pictures: number
  langs: string[]
  status: ExplainerStatus
  channel_id: string | null
  error?: string
}

export interface ExplainerBeat {
  key: string
  say: string
  say_id: string | null
  picture: string
  text: string | null
  camera: string
  more: number
  image_url: string | null
  versions: number
  error: string | null
}

export interface ExplainerProject extends ExplainerSummary {
  look: string
  flow_model: string
  intro?: { on: boolean; words: number; can_restore: boolean }
  shorts?: { items: number; picked: number; every: boolean; can_restore: boolean }
  layout?: ExplainerLayout
  voices?: Record<string, { voice: string; rate: string; pitch: string }>
  voice_custom?: boolean
  content_ids: Record<string, string>
  style: string
  outputs: Record<string, { kind: string; file: string; url: string | null; created: string; draft: boolean; block: string | null; seconds: number | null; lang: string | null }>
  blocks: { id: string; kind: string; name: string; number: number; wants_icon?: boolean; icon_url: string | null; icon_error: string | null; beats: ExplainerBeat[] }[]
}

/** How an Explainer's items come on screen, and which get icons. */
export interface ExplainerLayout {
  item_layout: "zoom" | "grouped"
  group_style: "grid" | "list"
  item_icons: "all" | "none" | "some"
  icon_items: string[]
  items: number
  /** Items on one grouped page. */
  page: number
  /** A big list: the app suggests grouped with icons off. */
  suggest_grouped: boolean
}

export interface LabStyle { id: string; name: string; prompt: string }
export interface LabRun {
  id: string
  created: number
  aspect: string
  model: string | null
  styles: LabStyle[]
  samples: string[]
  results: Record<string, Record<string, { file: string | null; error: string | null }>>
}

export interface YouTubeApp {
  configured: boolean
  redirect_uri: string
}

export interface ContentStats {
  total: number
  /** Videos in the recycle bin. */
  in_bin: number
  by_status: Partial<Record<ContentStatus, number>>
  total_duration_sec: number
  total_size_bytes: number
}

export type ContentPatch = Partial<Pick<Content, "title" | "description" | "tags" | "status" | "published_url" | "notes">> & {
  channel_id?: string | null
  scheduled_at?: string | null
  clear_schedule?: boolean
}

export interface FlowStatus {
  browser_open: boolean
  signed_in: boolean
  url: string | null
  signin_window_open: boolean
  /** A Flow job is drawing right now: this is the last status seen, not a fresh check */
  busy?: boolean
  message?: string
}

export class ApiError extends Error {}

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, {
      method,
      headers: body instanceof FormData || body === undefined ? undefined : { "content-type": "application/json" },
      body: body instanceof FormData ? body : body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError("Can't reach the LBRich backend — is it running on port 8010?")
  }
  if (!res.ok) {
    let detail = res.statusText
    try {
      const j = await res.json()
      detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail)
    } catch {
      /* not json */
    }
    if (res.status === 502 || res.status === 504) detail = "LBRich backend isn't running (start it on port 8010)"
    throw new ApiError(detail)
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T)
}

export const api = {
  health: () => req<{ ok: boolean }>("GET", "/api/health"),
  styles: () => req<ImageStyle[]>("GET", "/api/styles"),
  createStyle: (s: Omit<ImageStyle, "id" | "builtin">) => req<ImageStyle>("POST", "/api/styles", s),
  updateStyle: (id: string, s: Omit<ImageStyle, "id" | "builtin">) => req<ImageStyle>("PUT", `/api/styles/${id}`, s),
  deleteStyle: (id: string) => req<void>("DELETE", `/api/styles/${id}`),

  assets: (projectId: string, kind?: Asset["kind"]) =>
    req<Asset[]>("GET", `/api/projects/${projectId}/assets${kind ? `?kind=${kind}` : ""}`),
  upload: (projectId: string, file: File) => {
    const fd = new FormData()
    fd.append("file", file)
    return req<Asset>("POST", `/api/projects/${projectId}/assets/upload`, fd)
  },
  deleteAsset: (id: string) => req<void>("DELETE", `/api/assets/${id}`),

  generateImages: (
    projectId: string,
    body: { subject: string; style_id?: string | null; count: number; aspect_ratio?: string; provider: "flow" | "local"; palette?: string },
  ) => req<Job>("POST", `/api/projects/${projectId}/images/generate`, body),

  projectJobs: (projectId: string) => req<Job[]>("GET", `/api/projects/${encodeURIComponent(projectId)}/jobs`),
  flowStatus: () => req<FlowStatus>("GET", "/api/flow/status"),
  flowOpen: () => req<FlowStatus>("POST", "/api/flow/open"),
  flowSignin: (target: "flow" | "music" = "flow") =>
    req<{ opened: boolean; message: string }>("POST", `/api/flow/signin?target=${target}`),
  flowSigninFinish: () => req<FlowStatus>("POST", "/api/flow/signin/finish"),

  libraryTracks: (mood?: string) => req<LibraryTrack[]>("GET", `/api/library/tracks${mood ? `?mood=${mood}` : ""}`),
  libraryGenerate: (body: { mood_id: string; count: number; prompt?: string }) => req<Job>("POST", "/api/library/tracks/generate", body),
  libraryGenerateUntil: (body: { mood_id: string; minutes: number; batch_size?: number }) =>
    req<Job>("POST", "/api/library/tracks/generate-until", body),
  libraryUpload: (mood: string, file: File) => {
    const fd = new FormData()
    fd.append("file", file)
    return req<LibraryTrack>("POST", `/api/library/tracks/upload?mood=${mood}`, fd)
  },
  libraryUpdate: (id: string, patch: { title?: string; favorite?: boolean }) =>
    req<LibraryTrack>("PATCH", `/api/library/tracks/${id}?${new URLSearchParams(Object.entries(patch).map(([k, v]) => [k, String(v)]))}`),
  libraryDelete: (id: string) => req<void>("DELETE", `/api/library/tracks/${id}`),
  libraryFill: (mood_id: string, minutes: number) => req<LibraryTrack[]>("POST", "/api/library/fill", { mood_id, minutes }),

  /** Instant cached audio preview; same seed as a track = that track's opening. */
  sampleUrl: (mood: string, bpm: number, seed = "sample", seconds = 30) =>
    `/api/lofi/sample?${new URLSearchParams({ mood, bpm: String(bpm), seed, seconds: String(seconds) })}`,

  renderLofi: (projectId: string, body: unknown) => req<Job>("POST", `/api/projects/${projectId}/lofi/render`, body),
  lofiOptions: () =>
    req<{ palettes: { id: string; name: string; hex: string }[]; formats: { id: "person" | "minimal" | "scenery"; name: string }[] }>("GET", "/api/lofi/options"),
  /** One go: unused library songs + fresh Flow Music, one Flow picture, then render. Result has `render_job_id`. */
  makeLofi: (projectId: string, body: LofiMakeInput) => req<Job>("POST", `/api/projects/${projectId}/lofi/make`, body),
  previewLofi: (projectId: string, body: { mood_id: string; bpm: number; seconds: number; title: string }) =>
    req<Job>("POST", `/api/projects/${projectId}/lofi/preview`, body),

  job: (id: string) => req<Job>("GET", `/api/jobs/${id}`),
  jobs: (status?: "active" | Job["status"]) => req<Job[]>("GET", `/api/jobs${status ? `?status=${status}` : ""}`),
  cancelJob: (id: string) => req<Job>("POST", `/api/jobs/${id}/cancel`),
  retryJob: (id: string) => req<Job>("POST", `/api/jobs/${id}/retry`),
  flowHealth: () => req<FlowHealth>("GET", "/api/flow/health"),
  claudeStatus: (fresh = false) => req<ClaudeStatus>("GET", `/api/scripts/claude${fresh ? "?fresh=1" : ""}`),
  setClaudeModel: (model: string) => req<{ model: string }>("PUT", "/api/scripts/claude", { model }),
  newScript: (body: { format: ScriptFormat; brief: Record<string, unknown>; format_prompt?: string; channel_id?: string | null; skip_questions?: boolean; rewrite_of?: string }) =>
    req<{ draft: ScriptDraft; job: Job | null }>("POST", "/api/scripts", body),
  scriptDraft: (id: string) => req<{ draft: ScriptDraft; job: null }>("GET", `/api/scripts/${id}`),
  answerScript: (id: string, answers: Record<string, string | string[]>, skip = false) =>
    req<{ draft: ScriptDraft; job: Job | null }>("POST", `/api/scripts/${id}/answers`, { answers, skip }),
  scriptEarlier: (projectId: string) =>
    req<{ brief: Record<string, unknown>; questions: ScriptQuestion[]; answers: Record<string, string | string[]> } | null>("GET", `/api/scripts/earlier/${encodeURIComponent(projectId)}`),
  askScriptAgain: (id: string) => req<{ draft: ScriptDraft; job: Job | null }>("POST", `/api/scripts/${id}/ask`),
  flowRelaunch: () => req<{ ok: boolean }>("POST", "/api/flow/relaunch"),

  cinematicList: () => req<CinematicSummary[]>("GET", "/api/cinematic"),
  cinematic: (id: string) => req<CinematicStory>("GET", `/api/cinematic/${id}`),
  ideas: () => req<Idea[]>("GET", "/api/ideas"),
  addIdea: (body: { title: string; format: ProjectFormat; notes?: string; channel_id?: string | null; target_date?: string | null }) => req<Idea>("POST", "/api/ideas", body),
  updateIdea: (id: string, patch: Partial<Omit<Idea, "id" | "created_at">>) => req<Idea>("PATCH", `/api/ideas/${id}`, patch),
  deleteIdea: (id: string) => req<{ ok: boolean }>("DELETE", `/api/ideas/${id}`),
  overviewProjects: () => req<OverviewProject[]>("GET", "/api/overview/projects"),
  projectBin: () => req<BinnedProject[]>("GET", "/api/overview/bin"),
  binProject: (format: ProjectFormat, id: string) =>
    req<void>("POST", `/api/overview/projects/${format}/${encodeURIComponent(id)}/bin`),
  restoreProject: (format: ProjectFormat, id: string) =>
    req<void>("POST", `/api/overview/projects/${format}/${encodeURIComponent(id)}/restore`),
  deletePreview: (format: ProjectFormat, id: string) =>
    req<DeletePreview>("GET", `/api/overview/projects/${format}/${encodeURIComponent(id)}/delete-preview`),
  deleteProjectForever: (format: ProjectFormat, id: string) =>
    req<{ freed_bytes: number; videos_deleted: number; published_kept: number }>("DELETE", `/api/overview/projects/${format}/${encodeURIComponent(id)}`),
  setCinematicChannel: (id: string, channel_id: string | null) => req<{ channel_id: string | null }>("PUT", `/api/cinematic/${id}/channel`, { channel_id }),
  newCinematic: (body: CinematicNewInput) => req<{ id: string; title: string }>("POST", "/api/cinematic", body),
  cinematicOptions: () => req<CinematicOptions>("GET", "/api/cinematic/options"),
  cinematicStoryFile: (id: string) => req<StoryFile>("GET", `/api/cinematic/${id}/story`),
  saveCinematicStoryFile: (id: string, story: StoryFile) => req<{ id: string; problems: CinematicProblem[] }>("PUT", `/api/cinematic/${id}/story`, story),
  cinematicVoicePreview: (body: { id: string; rate?: string; pitch?: string; text?: string }) =>
    req<{ url: string }>("POST", "/api/cinematic/voice-preview", body),
  importCinematic: (text: string) => req<{ id: string; title: string; created: boolean }>("POST", "/api/cinematic/import", { text }),
  drawCinematic: (id: string, body: { keys?: string[] | null; missing_only?: boolean; model?: string | null }) =>
    req<Job>("POST", `/api/cinematic/${id}/draw`, body),
  uploadCinematicClip: (id: string, shot: string, file: File) => {
    const fd = new FormData()
    fd.append("file", file)
    return req<{ shot: string; seconds: number }>("POST", `/api/cinematic/${id}/clips/${shot}/upload`, fd)
  },
  makeCinematicFinal: (id: string) => req<Job>("POST", `/api/cinematic/${id}/final`),
  makeCinematicCut: (id: string, force_voice = false) => req<Job>("POST", `/api/cinematic/${id}/cut`, { force_voice }),
  makeCinematicClips: (id: string, body: { keys?: string[] | null; missing_only?: boolean; veo?: boolean; model?: string | null }) =>
    req<Job>("POST", `/api/cinematic/${id}/clips`, body),
  explainers: () => req<ExplainerSummary[]>("GET", "/api/explainers"),
  explainer: (id: string) => req<ExplainerProject>("GET", `/api/explainers/${id}`),
  explainerLooks: () => req<Record<string, string>>("GET", "/api/explainers/looks"),
  setExplainerLook: (channelId: string, look: string) => req<{ look: string }>("PUT", `/api/explainers/channels/${channelId}/look`, { look }),
  explainerChecks: (id: string) => req<{ level: "good" | "tip" | "warn"; topic: string; message: string }[]>("GET", `/api/explainers/${id}/checks`),
  labDefaults: () => req<{ styles: LabStyle[]; samples: string[]; models: string[] }>("GET", "/api/explainers/stylelab/defaults"),
  labRuns: () => req<LabRun[]>("GET", "/api/explainers/stylelab/runs"),
  labStart: (styles: LabStyle[], samples: string[], model: string | null) =>
    req<{ run: LabRun; job: Job }>("POST", "/api/explainers/stylelab/runs", { styles, samples, model }),
  setExplainerVoice: (channelId: string, body: { lang: string; voice?: string; rate?: string; pitch?: string; reset?: boolean }) =>
    req<Record<string, { voice: string; rate: string; pitch: string }>>("PUT", `/api/explainers/channels/${channelId}/voice`, body),
  setExplainerShorts: (id: string, every: boolean) =>
    req<{ items: number; picked: number; every: boolean; can_restore: boolean }>("PUT", `/api/explainers/${id}/shorts`, { every }),
  setExplainerLayout: (id: string, body: Partial<Pick<ExplainerLayout, "item_layout" | "group_style" | "item_icons" | "icon_items">>) =>
    req<ExplainerLayout>("PUT", `/api/explainers/${id}/layout`, body),
  setExplainerIntro: (id: string, on: boolean) =>
    req<{ on: boolean; words: number; can_restore: boolean }>("PUT", `/api/explainers/${id}/intro`, { on }),
  explainerPictureStyles: () => req<PictureStyle[]>("GET", "/api/explainers/picture-styles"),
  setPictureStyle: (channelId: string, name: string, prompt: string) =>
    req<{ id?: string; style_id?: string }>("PUT", `/api/explainers/channels/${channelId}/picture-style`, { name, prompt }),
  setFlowModel: (channelId: string, model: string) => req<{ model: string }>("PUT", `/api/explainers/channels/${channelId}/flow-model`, { model }),
  labRedraw: (runId: string, styles: string[]) => req<Job>("POST", `/api/explainers/stylelab/runs/${runId}/redraw`, styles),
  saveExplainerStyle: (name: string, prompt: string, channel_id: string | null) =>
    req<{ id: string }>("POST", "/api/explainers/styles", { name, prompt, channel_id }),
  explainerThumbs: (id: string) => req<ExplainerThumbs>("GET", `/api/explainers/${id}/thumbnails`),
  makeExplainerThumbs: (id: string) => req<ExplainerThumbs>("POST", `/api/explainers/${id}/thumbnails`),
  pickExplainerThumb: (id: string, style: string, words: Record<string, string>) =>
    req<ExplainerThumbs>("PUT", `/api/explainers/${id}/thumbnail`, { style, words }),
  explainerFormat: () => req<{ markdown: string }>("GET", "/api/explainers/script-format"),
  importExplainers: (text: string, channel_id: string | null, source = "") =>
    req<{ id: string; title?: string; created?: boolean }[]>("POST", "/api/explainers/import", { text, channel_id, source }),
  patchExplainer: (id: string, channel_id: string | null) => req<{ ok: boolean }>("PATCH", `/api/explainers/${id}`, { channel_id }),
  deleteExplainer: (id: string) => req<void>("DELETE", `/api/explainers/${id}`),
  buildExplainer: (id: string, body: { steps?: string[]; draft?: boolean; force?: boolean; keys?: string[] }) =>
    req<Job>("POST", `/api/explainers/${id}/build`, body),
  uploadExplainerPicture: (id: string, key: string, file: File) => {
    const fd = new FormData()
    fd.append("file", file)
    return req<{ n: number }>("POST", `/api/explainers/${id}/images/${key}/upload`, fd)
  },

  analyticsSync: () => req<Job>("POST", "/api/analytics/sync"),
  analyticsOverview: (days: number, platform?: string) =>
    req<AnalyticsOverview>("GET", `/api/analytics/overview?days=${days}${platform ? `&platform=${platform}` : ""}`),
  analyticsChannel: (id: string, days: number) => req<ChannelAnalytics>("GET", `/api/analytics/channels/${id}?days=${days}`),
  analyticsVideo: (id: string, days: number) => req<VideoAnalytics>("GET", `/api/analytics/videos/${id}?days=${days}`),
  analyticsForContent: (contentId: string) =>
    req<{ id: string; channel_id: string; platform: PlatformId; views: number; url: string | null }[]>("GET", `/api/analytics/content/${contentId}`),
  analyticsManual: (body: {
    channel_id: string
    date?: string
    followers?: number | null
    views?: number | null
    likes?: number | null
    comments?: number | null
    shares?: number | null
    post?: { id?: string; title?: string; url?: string; content_id?: string | null; published_at?: string } | null
  }) => req<{ ok: boolean }>("POST", "/api/analytics/manual", body),

  content: (f: { status?: string; mood?: string; q?: string; channel?: string; brand?: string; bin?: "true" } = {}) =>
    req<Content[]>("GET", `/api/content?${new URLSearchParams(Object.entries(f).filter(([, v]) => v) as [string, string][])}`),
  contentStats: () => req<ContentStats>("GET", "/api/content/stats"),
  contentItem: (id: string) => req<Content>("GET", `/api/content/${id}`),
  retryPublish: (id: string) => req<Content>("POST", `/api/content/${id}/publish-retry`),
  updateContent: (id: string, patch: ContentPatch) => req<Content>("PATCH", `/api/content/${id}`, patch),
  syncContentTracklist: (id: string) => req<Content>("POST", `/api/content/${id}/sync-tracklist`),
  /** Moves to the recycle bin; `permanent` (only for items already in the bin) deletes the files. */
  deleteContent: (id: string, permanent = false) => req<void>("DELETE", `/api/content/${id}${permanent ? "?permanent=true" : ""}`),
  restoreContent: (id: string) => req<Content>("POST", `/api/content/${id}/restore`),
  emptyBin: () => req<void>("DELETE", "/api/content/bin"),

  thumbnailOptions: () =>
    req<{ fonts: { id: string; name: string }[]; layouts: Record<ThumbLayout, string>; defaults: ThumbSpec }>("GET", "/api/thumbnails/options"),
  thumbnailEditor: (contentId: string) =>
    req<{ spec: ThumbSpec; sources: ThumbSourceItem[]; context: Record<string, string> }>("GET", `/api/content/${contentId}/thumbnail/editor`),
  /** Rendered exactly like the final file; returns a JPEG blob. */
  thumbnailPreview: async (contentId: string, spec: ThumbSpec, signal?: AbortSignal) => {
    const res = await fetch(`/api/content/${contentId}/thumbnail/preview`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(spec),
      signal,
    })
    if (!res.ok) throw new ApiError((await res.json().catch(() => ({}))).detail ?? "Preview failed")
    return { blob: await res.blob(), bytes: Number(res.headers.get("X-Bytes") ?? 0) }
  },
  saveThumbnail: (contentId: string, spec: ThumbSpec) => req<Content>("POST", `/api/content/${contentId}/thumbnail`, spec),
  saveChannelThumbnailStyle: (channelId: string, spec: ThumbSpec) => req<Channel>("POST", `/api/channels/${channelId}/thumbnail-style`, spec),

  platforms: () => req<Record<PlatformId, PlatformInfo>>("GET", "/api/platforms"),
  channels: () => req<Channel[]>("GET", "/api/channels"),
  createChannel: (c: ChannelInput) => req<Channel>("POST", "/api/channels", c),
  updateChannel: (id: string, c: ChannelInput) => req<Channel>("PUT", `/api/channels/${id}`, c),
  deleteChannel: (id: string) => req<void>("DELETE", `/api/channels/${id}`),

  brands: () => req<Brand[]>("GET", "/api/brands"),
  brandsSummary: () => req<Record<string, BrandSummary>>("GET", "/api/brands/summary"),
  createBrand: (b: BrandInput) => req<Brand>("POST", "/api/brands", b),
  updateBrand: (id: string, b: Partial<BrandInput>) => req<Brand>("PUT", `/api/brands/${id}`, b),
  deleteBrand: (id: string) => req<void>("DELETE", `/api/brands/${id}`),
  connectChannel: (id: string, returnTo: string) =>
    req<{ url: string }>("POST", `/api/channels/${id}/connect?return_to=${encodeURIComponent(returnTo)}`),
  refreshChannel: (id: string) => req<Channel>("POST", `/api/channels/${id}/refresh`),
  disconnectChannel: (id: string) => req<Channel>("POST", `/api/channels/${id}/disconnect`),
  applyChannelDefaults: (contentId: string) => req<Content>("POST", `/api/content/${contentId}/apply-channel-defaults`),

  youtubeApp: () => req<YouTubeApp>("GET", "/api/youtube/app"),
  socialApps: () => req<SocialApps>("GET", "/api/social/apps"),
  saveSocialApp: (provider: "tiktok" | "meta", key: string, secret: string) =>
    req<SocialApps>("POST", `/api/social/apps/${provider}`, { key, secret }),
  metaPages: (channelId: string) =>
    req<{ pages: MetaPage[]; page_id: string | null; needs_instagram: boolean }>("GET", `/api/channels/${channelId}/meta/pages`),
  pickMetaPage: (channelId: string, pageId: string) => req<Channel>("POST", `/api/channels/${channelId}/meta/page?page_id=${pageId}`),
  tiktokCreator: (channelId: string) =>
    req<{ privacy_level_options?: string[]; max_video_post_duration_sec?: number; creator_nickname?: string }>("GET", `/api/channels/${channelId}/tiktok/creator`),
  postToPlatform: (contentId: string, body: { channel_id: string; mode?: "direct" | "draft"; privacy?: string; allow_comment?: boolean; share_to_feed?: boolean }) =>
    req<Job>("POST", `/api/content/${contentId}/post`, body),
  channelYouTube: (id: string) => req<ChannelYouTubeDetails>("GET", `/api/channels/${id}/youtube`),
  updateChannelYouTube: (
    id: string,
    body: Partial<Pick<ChannelYouTubeDetails, "description" | "keywords" | "country" | "default_language" | "unsubscribed_trailer" | "made_for_kids" | "localizations">>,
  ) => req<ChannelYouTubeDetails>("PUT", `/api/channels/${id}/youtube`, body),
  bannerOptions: () =>
    req<{ layouts: Record<string, string>; defaults: BannerSpec; safe: { w: number; h: number }; size: { w: number; h: number } }>("GET", "/api/banners/options"),
  bannerPreview: async (id: string, spec: BannerSpec, signal?: AbortSignal) => {
    const res = await fetch(`/api/channels/${id}/banner/preview`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(spec), signal })
    if (!res.ok) throw new ApiError((await res.json().catch(() => ({}))).detail ?? "Preview failed")
    return res.blob()
  },
  applyBanner: (id: string, spec: BannerSpec) => req<{ url: string; file: string; bytes: number }>("POST", `/api/channels/${id}/banner`, spec),
  setWatermark: (id: string, file: File, timing: string, offsetMs: number, durationMs?: number) => {
    const fd = new FormData()
    fd.append("file", file)
    const q = new URLSearchParams({ timing, offset_ms: String(offsetMs), ...(durationMs ? { duration_ms: String(durationMs) } : {}) })
    return req<{ ok: boolean }>("POST", `/api/channels/${id}/watermark?${q}`, fd)
  },
  removeWatermark: (id: string) => req<void>("DELETE", `/api/channels/${id}/watermark`),
  youtubeClientSecret: (file: File) => {
    const fd = new FormData()
    fd.append("file", file)
    return req<{ type: string; client_id: string }>("POST", "/api/youtube/client-secret", fd)
  },
  uploadToYouTube: (
    contentId: string,
    body: {
      privacy: "private" | "unlisted" | "public"; publish_at?: string | null; made_for_kids: boolean; notify_subscribers: boolean; set_thumbnail: boolean
      category_id?: string; default_language?: string | null; license?: "youtube" | "creativeCommon"
      embeddable?: boolean; public_stats_viewable?: boolean; contains_synthetic_media?: boolean | null
    },
  ) => req<Job>("POST", `/api/content/${contentId}/youtube`, body),
}

/** Poll a job until it finishes. */
export function useJob(jobId: string | undefined, onDone?: (job: Job) => void) {
  const [job, setJob] = useState<Job | null>(null)
  useEffect(() => {
    if (!jobId) {
      setJob(null)
      return
    }
    let stop = false
    let t: ReturnType<typeof setTimeout>
    const tick = async () => {
      try {
        const j = await api.job(jobId)
        if (stop) return
        setJob(j)
        if (j.status === "done" || j.status === "failed" || j.status === "cancelled") {
          onDone?.(j)
          return
        }
      } catch {
        /* backend briefly unavailable — keep polling */
      }
      t = setTimeout(tick, 1000)
    }
    tick()
    // Safari pauses timers in background windows (e.g. while the Flow Chrome is in front): check again
    // the moment LBRich is looked at, so a finished job never looks stuck.
    const wake = () => {
      if (stop || document.visibilityState !== "visible") return
      clearTimeout(t)
      tick()
    }
    document.addEventListener("visibilitychange", wake)
    window.addEventListener("focus", wake)
    return () => {
      stop = true
      clearTimeout(t)
      document.removeEventListener("visibilitychange", wake)
      window.removeEventListener("focus", wake)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId])
  return job
}

/** Fetch-on-mount helper with manual refresh. */
export function useApi<T>(load: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [nonce, setNonce] = useState(0)
  useEffect(() => {
    let live = true
    load()
      .then((d) => live && (setData(d), setError(null)))
      .catch((e: Error) => live && setError(e.message))
    return () => {
      live = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce])
  return { data, error, refresh: () => setNonce((n) => n + 1) }
}

export type ExplainerThumbOption = {
  style: string
  label: string
  urls: Record<string, string | null>
  writes: boolean
  words: Record<string, string | null>
}
export type ExplainerThumbs = {
  style: string | null
  default_style?: string
  chosen: Record<string, string | null>
  options: ExplainerThumbOption[]
}


export type ClaudeStatus = {
  installed: boolean
  signed_in: boolean
  version: string | null
  auth: string | null
  path: string | null
  error: string | null
  model: string
  models: string[]
}

export type ScriptFormat = "cinematic" | "explainer"

export type ScriptQuestion = { id: string; question: string; why?: string; options: string[]; allow_custom: boolean; multi?: boolean }

export type ScriptDraft = {
  id: string
  format: ScriptFormat
  brief: Record<string, unknown>
  channel_id: string | null
  session_id: string | null
  questions: ScriptQuestion[]
  answers: Record<string, string | string[]>
  skipped: boolean
  status: "new" | "asking" | "questions" | "writing" | "done" | "failed"
  rewrite_of?: string | null
  project_id: string | null
  result?: { id: string; title: string; url: string; count?: number }
  error: string | null
  created: string
  updated: string
}

export type PictureStyle = { id: string; name: string; prompt: string; saved: boolean; samples: string[] }
