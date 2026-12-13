import { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import { AlertTriangle, ChevronDown, Download, ExternalLink, Loader2, Settings2, SquarePlay, Upload } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Label } from "@/components/ui/label"
import { Progress } from "@/components/ui/progress"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Switch } from "@/components/ui/switch"
import { PLATFORM_LABEL } from "@/components/channels/channel-dialog"
import { api, useJob, type Channel, type Content } from "@/lib/api"
import { cn } from "@/lib/utils"

type Privacy = "private" | "unlisted" | "public"

/** YouTube categories worth offering for faceless videos. */
const CATEGORIES: [string, string][] = [
  ["10", "Music"], ["27", "Education"], ["1", "Film & Animation"], ["24", "Entertainment"], ["22", "People & Blogs"],
  ["26", "Howto & Style"], ["28", "Science & Technology"], ["19", "Travel & Events"], ["20", "Gaming"], ["25", "News & Politics"],
]
const LANGUAGES: [string, string][] = [["", "Not set"], ["en", "English"], ["id", "Indonesian"], ["es", "Spanish"], ["pt", "Portuguese"], ["ja", "Japanese"], ["ko", "Korean"], ["de", "German"], ["fr", "French"]]
const categoryFor = (kind: string) => (kind.startsWith("explainer") ? "27" : kind.startsWith("cinematic") ? "1" : "10")
const languageFor = (kind: string) => (kind.startsWith("explainer") ? "id" : "")

type Extra = {
  category_id: string
  default_language: string
  made_for_kids: boolean
  license: "youtube" | "creativeCommon"
  embeddable: boolean
  public_stats_viewable: boolean
  contains_synthetic_media: boolean
}
const extraKey = (channelId: string, kind: string) => `lbrich.yt-settings.${channelId}.${kind.split("_")[0]}`
/** Last settings used on this channel for this format, so you set them once. */
function loadExtra(channelId: string, kind: string): Extra {
  const base: Extra = {
    category_id: categoryFor(kind), default_language: languageFor(kind), made_for_kids: false, license: "youtube",
    embeddable: true, public_stats_viewable: true, contains_synthetic_media: false,
  }
  try {
    return { ...base, ...JSON.parse(localStorage.getItem(extraKey(channelId, kind)) ?? "{}") }
  } catch {
    return base
  }
}

function Toggle({ label, hint, checked, onChange }: { label: string; hint: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex items-center justify-between gap-3 rounded-lg border p-2.5">
      <span><span className="block text-sm">{label}</span><span className="text-xs text-muted-foreground">{hint}</span></span>
      <Switch checked={checked} onCheckedChange={onChange} />
    </label>
  )
}

/** Publish a finished video to its channel's platform. */
export function PublishSection({ item, channel, onChanged }: { item: Content; channel: Channel | null; onChanged: (c: Content) => void }) {
  const [privacy, setPrivacy] = useState<Privacy>(channel?.default_privacy ?? "public")
  const [useSchedule, setUseSchedule] = useState(!!item.scheduled_at && new Date(item.scheduled_at) > new Date())
  const [notify, setNotify] = useState(channel?.notify_subscribers ?? true)
  const [thumb, setThumb] = useState(true)
  const [jobId, setJobId] = useState<string | undefined>(item.upload_status === "uploading" ? (item.upload_job_id ?? undefined) : undefined)
  const [extra, setExtraState] = useState<Extra>(() => loadExtra(channel?.id ?? "", item.kind))
  const [more, setMore] = useState(false)
  const setExtra = (p: Partial<Extra>) =>
    setExtraState((e) => {
      const next = { ...e, ...p }
      if (channel) localStorage.setItem(extraKey(channel.id, item.kind), JSON.stringify(next))
      return next
    })

  useEffect(() => {
    setPrivacy(channel?.default_privacy ?? "public")
    setNotify(channel?.notify_subscribers ?? true)
    setExtraState(loadExtra(channel?.id ?? "", item.kind))
  }, [channel?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  const job = useJob(jobId, async (j) => {
    setJobId(undefined)
    onChanged(await api.contentItem(item.id))
    if (j.status === "done") {
      toast.success(j.message || "Uploaded")
      const w = (j.result as { warning?: string }).warning
      if (w) toast.warning(w, { duration: 10000 })
    } else toast.error(j.message || "Upload failed", { duration: 10000 })
  })

  const futureSchedule = item.scheduled_at && new Date(item.scheduled_at) > new Date()
  const isYouTube = channel && (channel.platform === "youtube" || channel.platform === "youtube_shorts")

  const header = (
    <div className="flex items-center gap-2.5 font-medium">
      <span className="flex size-7 items-center justify-center rounded-lg bg-red-500/15 text-red-600"><SquarePlay className="size-4" /></span> Publish
      {channel && (
        <span className="flex items-center gap-1.5 text-xs font-normal text-muted-foreground">
          to <span className="size-2 rounded-full" style={{ background: channel.color }} /> {channel.name} · {PLATFORM_LABEL[channel.platform]}
        </span>
      )}
    </div>
  )

  if (!channel) {
    return (
      <div className="space-y-1 rounded-2xl border border-dashed bg-card p-4 text-sm">
        {header}
        <p className="text-muted-foreground">Pick a channel above to publish this video.</p>
      </div>
    )
  }

  if (item.youtube_video_id && !jobId) {
    return (
      <div className="space-y-2 rounded-2xl border bg-card p-4 text-sm">
        {header}
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded-full bg-muted px-2 py-0.5 text-xs capitalize">On YouTube · {item.youtube_privacy}</span>
          {item.status === "scheduled" && item.scheduled_at && (
            <span className="text-xs text-muted-foreground">goes public {new Date(item.scheduled_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}</span>
          )}
          <div className="flex-1" />
          <Button size="sm" variant="outline" asChild>
            <a href={`https://youtu.be/${item.youtube_video_id}`} target="_blank" rel="noreferrer"><ExternalLink /> Watch</a>
          </Button>
          <Button size="sm" variant="outline" asChild>
            <a href={`https://studio.youtube.com/video/${item.youtube_video_id}/edit`} target="_blank" rel="noreferrer"><ExternalLink /> Studio</a>
          </Button>
        </div>
        {item.upload_warning && <p className="flex gap-1.5 text-xs text-amber-600"><AlertTriangle className="size-3.5 shrink-0" /> {item.upload_warning}</p>}
      </div>
    )
  }

  if (!isYouTube) {
    return (
      <div className="space-y-2 rounded-2xl border bg-card p-4 text-sm">
        {header}
        <p className="text-muted-foreground">
          Direct posting to {PLATFORM_LABEL[channel.platform]} isn't connected yet. Download the video and caption, post it in the app, then mark
          it Published and paste the link.
        </p>
        {item.video_url && (
          <Button size="sm" variant="outline" asChild><a href={item.video_url} download><Download /> Download video</a></Button>
        )}
      </div>
    )
  }

  if (!channel.connected) {
    return (
      <div className="space-y-1 rounded-2xl border border-dashed bg-card p-4 text-sm">
        {header}
        <p className="text-muted-foreground">
          “{channel.name}” isn't connected yet — sign it in under <Link to="/channels" className="underline">Brands → Accounts</Link>.
        </p>
      </div>
    )
  }

  const uploading = !!jobId
  const start = async () => {
    try {
      const j = await api.uploadToYouTube(item.id, {
        privacy,
        publish_at: useSchedule && futureSchedule ? item.scheduled_at : null,
        notify_subscribers: notify,
        set_thumbnail: thumb,
        ...extra,
        default_language: extra.default_language || null,
      })
      setJobId(j.id)
      onChanged({ ...item, upload_status: "uploading", upload_job_id: j.id, upload_error: null })
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  return (
    <fieldset disabled={uploading} className="space-y-3 rounded-2xl border bg-card p-4 text-sm">
      {header}
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-2">
          <Label>Visibility</Label>
          <Select value={privacy} onValueChange={(v) => setPrivacy(v as Privacy)} disabled={useSchedule && !!futureSchedule}>
            <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="public">Public</SelectItem>
              <SelectItem value="unlisted">Unlisted</SelectItem>
              <SelectItem value="private">Private</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <label className="flex items-center justify-between gap-3 rounded-lg border p-2.5">
          <span>
            <span className="block font-medium">Use publish date</span>
            <span className="text-xs text-muted-foreground">
              {futureSchedule ? new Date(item.scheduled_at!).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "Set a future date above first"}
            </span>
          </span>
          <Switch checked={useSchedule && !!futureSchedule} disabled={!futureSchedule} onCheckedChange={setUseSchedule} />
        </label>
      </div>
      <div className="flex flex-wrap gap-x-5 gap-y-2">
        <label className="flex items-center gap-2"><Checkbox checked={notify} onCheckedChange={(v) => setNotify(!!v)} /> Notify subscribers</label>
        <label className="flex items-center gap-2"><Checkbox checked={thumb} onCheckedChange={(v) => setThumb(!!v)} /> Use LBRich thumbnail</label>
      </div>
      <div className="rounded-xl border">
        <button type="button" onClick={() => setMore((m) => !m)} className="flex w-full items-center gap-2 p-2.5 text-left">
          <Settings2 className="size-4 text-muted-foreground" />
          <span className="flex-1">
            <span className="block font-medium">More settings</span>
            <span className="text-xs text-muted-foreground">
              {CATEGORIES.find(([id]) => id === extra.category_id)?.[1] ?? "Music"} · {extra.made_for_kids ? "Made for kids" : "Not for kids"}
              {extra.default_language ? ` · ${LANGUAGES.find(([id]) => id === extra.default_language)?.[1]}` : ""}
              {extra.contains_synthetic_media ? " · AI content disclosed" : ""}
            </span>
          </span>
          <ChevronDown className={cn("size-4 transition-transform", more && "rotate-180")} />
        </button>
        {more && (
          <div className="space-y-3 border-t p-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-2">
                <Label>Category</Label>
                <Select value={extra.category_id} onValueChange={(v) => setExtra({ category_id: v })}>
                  <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                  <SelectContent>{CATEGORIES.map(([id, name]) => <SelectItem key={id} value={id}>{name}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label>Video language</Label>
                <Select value={extra.default_language || "none"} onValueChange={(v) => setExtra({ default_language: v === "none" ? "" : v })}>
                  <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                  <SelectContent>{LANGUAGES.map(([id, name]) => <SelectItem key={id || "none"} value={id || "none"}>{name}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label>Licence</Label>
                <Select value={extra.license} onValueChange={(v) => setExtra({ license: v as Extra["license"] })}>
                  <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="youtube">Standard YouTube licence</SelectItem>
                    <SelectItem value="creativeCommon">Creative Commons (reuse allowed)</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              <Toggle label="Made for kids" hint="Turns off comments and personalised ads" checked={extra.made_for_kids} onChange={(v) => setExtra({ made_for_kids: v })} />
              <Toggle label="Altered or synthetic content" hint="Tell YouTube realistic parts are AI-made" checked={extra.contains_synthetic_media} onChange={(v) => setExtra({ contains_synthetic_media: v })} />
              <Toggle label="Allow embedding" hint="Other sites can embed the video" checked={extra.embeddable} onChange={(v) => setExtra({ embeddable: v })} />
              <Toggle label="Show like count" hint="Viewers can see how many likes it has" checked={extra.public_stats_viewable} onChange={(v) => setExtra({ public_stats_viewable: v })} />
            </div>
            <p className="text-[11px] text-muted-foreground">Remembered for {channel.name}'s {item.kind.split("_")[0]} videos.</p>
          </div>
        )}
      </div>
      {(item.upload_status === "failed" || item.upload_status === "rejected") && item.upload_error && !uploading && (
        <p className="flex gap-1.5 rounded-lg bg-destructive/10 p-2 text-xs text-destructive"><AlertTriangle className="size-3.5 shrink-0" /> {item.upload_error}</p>
      )}
      {uploading && job ? (
        <div className="space-y-1">
          <div className="flex justify-between text-xs text-muted-foreground">
            <span>{job.message || "Starting upload…"}</span>
            <span className="tabular-nums">{Math.round(job.progress)}%</span>
          </div>
          <Progress value={job.progress} />
        </div>
      ) : (
        <Button onClick={start} className="w-full">
          {uploading ? <Loader2 className="animate-spin" /> : <Upload />}
          {useSchedule && futureSchedule ? `Upload & schedule on ${channel.name}` : `Upload to ${channel.name} as ${privacy}`}
        </Button>
      )}
      <p className="text-[11px] text-muted-foreground">Uses the title, description and tags from Details — save edits first. New API projects can only upload as private until YouTube audits them.</p>
    </fieldset>
  )
}
