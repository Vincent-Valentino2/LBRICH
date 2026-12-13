import { useEffect, useState } from "react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { PLATFORM_LABEL } from "@/components/channels/channel-dialog"
import { api, useApi, type ChannelStatsRow } from "@/lib/api"

type Num = string
const toNum = (v: Num) => (v.trim() === "" ? null : Math.max(0, Math.round(Number(v.replace(/[,\s]/g, "")))))

/** Record numbers read off TikTok / Instagram / Facebook (or any channel). */
export function ManualStatsDialog({
  open,
  channels,
  defaultChannelId,
  onClose,
  onSaved,
}: {
  open: boolean
  channels: ChannelStatsRow[]
  defaultChannelId?: string
  onClose: () => void
  onSaved: () => void
}) {
  const [channelId, setChannelId] = useState("")
  const [target, setTarget] = useState<"account" | "post">("account")
  const [postId, setPostId] = useState("new")
  const [title, setTitle] = useState("")
  const [url, setUrl] = useState("")
  const [contentId, setContentId] = useState("none")
  const [vals, setVals] = useState<Record<string, Num>>({ followers: "", views: "", likes: "", comments: "", shares: "" })
  const ch = channels.find((c) => c.id === channelId)
  const detail = useApi(() => (channelId ? api.analyticsChannel(channelId, 28) : Promise.resolve(null)), [channelId, open])
  const content = useApi(() => api.content({ channel: channelId || undefined }), [channelId])

  useEffect(() => {
    if (!open) return
    setChannelId(defaultChannelId ?? channels.find((c) => c.manual)?.id ?? channels[0]?.id ?? "")
    setTarget("account")
    setPostId("new")
    setTitle("")
    setUrl("")
    setContentId("none")
    setVals({ followers: "", views: "", likes: "", comments: "", shares: "" })
  }, [open]) // eslint-disable-line react-hooks/exhaustive-deps

  const save = async () => {
    try {
      await api.analyticsManual({
        channel_id: channelId,
        followers: target === "account" ? toNum(vals.followers) : null,
        views: toNum(vals.views),
        likes: toNum(vals.likes),
        comments: toNum(vals.comments),
        shares: toNum(vals.shares),
        post:
          target === "post"
            ? postId === "new"
              ? { title: title.trim(), url: url.trim() || undefined, content_id: contentId === "none" ? null : contentId }
              : { id: postId }
            : null,
      })
      toast.success("Stats recorded")
      onSaved()
      onClose()
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  const numField = (k: string, label: string) => (
    <div className="space-y-1.5">
      <Label htmlFor={`m-${k}`} className="text-xs">{label}</Label>
      <Input id={`m-${k}`} inputMode="numeric" value={vals[k]} onChange={(e) => setVals({ ...vals, [k]: e.target.value })} placeholder="—" />
    </div>
  )

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Add stats</DialogTitle>
          <DialogDescription>
            Copy the current totals from the platform's own insights. LBRich works out the daily change between entries — add them every few days for a trend.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label className="text-xs">Channel</Label>
              <Select value={channelId} onValueChange={(v) => (setChannelId(v), setPostId("new"))}>
                <SelectTrigger className="w-full"><SelectValue placeholder="Channel" /></SelectTrigger>
                <SelectContent>
                  {channels.map((c) => <SelectItem key={c.id} value={c.id}>{c.name} · {PLATFORM_LABEL[c.platform]}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs">For</Label>
              <Select value={target} onValueChange={(v) => setTarget(v as "account" | "post")}>
                <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="account">Whole account</SelectItem>
                  <SelectItem value="post">One video / post</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>
          {ch && !ch.manual && (
            <p className="rounded-lg bg-muted p-2 text-xs text-muted-foreground">This channel syncs from the YouTube API automatically — manual numbers are only needed for other platforms.</p>
          )}
          {target === "post" && (
            <div className="space-y-3 rounded-xl border p-3">
              <Select value={postId} onValueChange={setPostId}>
                <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="new">+ New post</SelectItem>
                  {detail.data?.videos.map((v) => <SelectItem key={v.id} value={v.id}>{v.title}</SelectItem>)}
                </SelectContent>
              </Select>
              {postId === "new" && (
                <>
                  <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Title / caption" />
                  <Input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="Link to the post (optional)" />
                  <Select value={contentId} onValueChange={setContentId}>
                    <SelectTrigger className="w-full"><SelectValue placeholder="LBRich video" /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="none">Not made in LBRich</SelectItem>
                      {content.data?.map((c) => <SelectItem key={c.id} value={c.id}>{c.title}</SelectItem>)}
                    </SelectContent>
                  </Select>
                </>
              )}
            </div>
          )}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            {target === "account" && numField("followers", "Followers")}
            {numField("views", target === "account" ? "Total views" : "Views")}
            {numField("likes", "Likes")}
            {numField("comments", "Comments")}
            {numField("shares", "Shares")}
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button onClick={save} disabled={!channelId || (target === "post" && postId === "new" && !title.trim())}>Save stats</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
