import { useState } from "react"
import { Link } from "react-router-dom"
import { AlertTriangle, ExternalLink, Loader2, Send } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Progress } from "@/components/ui/progress"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { PLATFORM_LABEL } from "@/components/channels/channel-dialog"
import { api, useApi, useJob, type Channel, type Content } from "@/lib/api"

const SOCIAL = ["tiktok", "facebook", "instagram"] as const

/** TikTok mode: drafts work for every app; direct posting is private until TikTok audits the app. */
const TIKTOK_MODES = {
  draft: { label: "Send to TikTok drafts", mode: "draft", privacy: "SELF_ONLY" },
  private: { label: "Post now — only me", mode: "direct", privacy: "SELF_ONLY" },
  friends: { label: "Post now — friends", mode: "direct", privacy: "MUTUAL_FOLLOW_FRIENDS" },
  public: { label: "Post now — public (audited apps)", mode: "direct", privacy: "PUBLIC_TO_EVERYONE" },
} as const

/** Post a finished video to the TikTok, Facebook and Instagram accounts of its brand. */
export function SocialPublish({ item, channels, onChanged }: { item: Content; channels: Channel[]; onChanged: (c: Content) => void }) {
  const brands = useApi(() => api.brands(), [])
  const own = channels.find((c) => c.id === item.channel_id)
  const brand = brands.data?.find((b) => b.channels.some((c) => c.id === item.channel_id))
  const pool = brand ? brand.channels : channels
  const targets = pool.filter((c) => (SOCIAL as readonly string[]).includes(c.platform))

  if (!brands.data) return null
  return (
    <div className="space-y-2 rounded-2xl border bg-card p-4 text-sm">
      <div className="flex items-center gap-2.5 font-medium">
        <span className="flex size-7 items-center justify-center rounded-lg bg-teal-500/15 text-teal-600 dark:text-teal-300"><Send className="size-4" /></span> Also post to
        {brand && <span className="text-xs font-normal text-muted-foreground">{brand.name}'s other platforms</span>}
      </div>
      {targets.length === 0 ? (
        <p className="text-xs text-muted-foreground">
          {own ? "This brand has no TikTok, Facebook or Instagram account yet." : "Assign this video to a channel first."}{" "}
          <Link to={brand ? `/channels?brand=${brand.id}&tab=tiktok` : "/channels"} className="underline">Add one in Brands</Link>.
        </p>
      ) : (
        targets.map((c) => <Target key={c.id} item={item} channel={c} onChanged={onChanged} />)
      )}
    </div>
  )
}

function Target({ item, channel, onChanged }: { item: Content; channel: Channel; onChanged: (c: Content) => void }) {
  const post = item.posts?.[channel.id]
  const [tiktokMode, setTiktokMode] = useState<keyof typeof TIKTOK_MODES>("draft")
  const [jobId, setJobId] = useState<string | undefined>(post?.status === "uploading" ? post.job_id : undefined)
  const job = useJob(jobId, async (j) => {
    setJobId(undefined)
    onChanged(await api.contentItem(item.id))
    if (j.status === "done") toast.success(j.message || "Posted")
    else toast.error(j.message || "Posting failed", { duration: 12000 })
  })
  const tooLongForIg = channel.platform === "instagram" && item.duration_sec > 15 * 60
  const busy = !!jobId

  const start = async () => {
    try {
      const m = TIKTOK_MODES[tiktokMode]
      const j = await api.postToPlatform(item.id, {
        channel_id: channel.id,
        ...(channel.platform === "tiktok" ? { mode: m.mode, privacy: m.privacy } : {}),
      })
      setJobId(j.id)
    } catch (e) {
      toast.error((e as Error).message, { duration: 10000 })
    }
  }

  return (
    <div className="space-y-2 rounded-lg bg-muted/40 p-2.5">
      <div className="flex flex-wrap items-center gap-2">
        <div className="min-w-0 flex-1">
          <div className="font-medium">{PLATFORM_LABEL[channel.platform]}</div>
          <div className="truncate text-xs text-muted-foreground">{channel.external_title ?? channel.name}</div>
        </div>
        {post?.url && (
          <Button size="sm" variant="ghost" asChild>
            <a href={post.url} target="_blank" rel="noreferrer"><ExternalLink /> Open</a>
          </Button>
        )}
        {!channel.connected ? (
          <Button size="sm" variant="outline" asChild>
            <Link to={`/channels?brand=${channel.brand_id}&tab=${channel.platform}`}>Sign in first</Link>
          </Button>
        ) : (
          <>
            {channel.platform === "tiktok" && (
              <Select value={tiktokMode} onValueChange={(v) => setTiktokMode(v as keyof typeof TIKTOK_MODES)} disabled={busy}>
                <SelectTrigger size="sm" className="w-56"><SelectValue /></SelectTrigger>
                <SelectContent>
                  {Object.entries(TIKTOK_MODES).map(([k, m]) => <SelectItem key={k} value={k}>{m.label}</SelectItem>)}
                </SelectContent>
              </Select>
            )}
            <Button size="sm" disabled={busy || tooLongForIg || !item.video_url} onClick={start}>
              {busy ? <Loader2 className="animate-spin" /> : <Send />} {post?.status === "done" || post?.status === "draft" ? "Post again" : "Post"}
            </Button>
          </>
        )}
      </div>
      {busy && job && (
        <div className="space-y-1">
          <Progress value={job.progress} />
          <div className="text-xs text-muted-foreground">{job.message}</div>
        </div>
      )}
      {!busy && post?.status === "done" && <p className="text-xs text-emerald-600">Posted {post.at ? new Date(post.at).toLocaleString() : ""}</p>}
      {!busy && post?.status === "draft" && <p className="text-xs text-emerald-600">In your TikTok drafts — open the TikTok app to add sound and post.</p>}
      {!busy && post?.status === "processing" && <p className="text-xs text-muted-foreground">TikTok is still processing it — check the TikTok app.</p>}
      {!busy && post?.status === "failed" && post.error && (
        <p className="flex gap-1.5 text-xs text-destructive"><AlertTriangle className="size-3.5 shrink-0" /> <span className="[overflow-wrap:anywhere]">{post.error}</span></p>
      )}
      {tooLongForIg && <p className="text-xs text-muted-foreground">Instagram Reels can be at most 15 minutes — this video is longer.</p>}
    </div>
  )
}
