import { useEffect, useRef, useState } from "react"
import { Link } from "react-router-dom"
import {
  ArrowLeft, CalendarClock, ChartLine, Check, Copy, Download, ExternalLink, FileText, Film, Hash, ImageIcon, ListMusic, ListRestart,
  MoreHorizontal, NotebookPen, Palette, Save, Send, SquarePlay, Trash2, Type, X,
} from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet"
import { Textarea } from "@/components/ui/textarea"
import { api, useApi, type Channel, type Content, type ContentStatus } from "@/lib/api"
import { moodById } from "@/lib/lofi"
import { cn } from "@/lib/utils"
import { CONTENT_STATUS, STATUS_ORDER, fmtBytes, fmtLength, toLocalInput } from "@/components/content/content-meta"
import { PublishSection } from "@/components/content/youtube-upload"
import { SocialPublish } from "@/components/content/social-publish"
import { ThumbnailEditor } from "@/components/content/thumbnail-editor"
import { PLATFORM_LABEL } from "@/components/channels/channel-dialog"
import { PublishLine } from "@/components/content/publish-state"

type Draft = { title: string; description: string; tags: string; notes: string; published_url: string }
const toDraft = (c: Content): Draft => ({
  title: c.title,
  description: c.description,
  tags: c.tags.join(", "),
  notes: c.notes,
  published_url: c.published_url ?? "",
})
const splitTags = (s: string) => s.split(",").map((t) => t.trim()).filter(Boolean)

/** Dot colour per status, matching CONTENT_STATUS. */
const STATUS_DOT: Record<ContentStatus, string> = {
  draft: "bg-slate-400", ready: "bg-emerald-500", scheduled: "bg-indigo-500", published: "bg-green-600", archived: "bg-zinc-400",
}

type Pane = "details" | "publish" | "files"

/** A section card with a tinted icon, so each area of the page is easy to find by colour. */
function Section({ icon: Icon, tint, title, aside, children, className }: {
  icon: typeof Film; tint: string; title: string; aside?: React.ReactNode; children: React.ReactNode; className?: string
}) {
  return (
    <section className={cn("rounded-2xl border bg-card p-4", className)}>
      <div className="mb-3 flex items-center gap-2.5">
        <span className={cn("flex size-7 items-center justify-center rounded-lg", tint)}><Icon className="size-4" /></span>
        <h3 className="font-medium">{title}</h3>
        <div className="ml-auto flex items-center gap-1">{aside}</div>
      </div>
      {children}
    </section>
  )
}

/** Counter that turns amber near the limit and red over it. */
function Count({ n, max }: { n: number; max: number }) {
  return (
    <span className={cn("text-[11px] tabular-nums", n > max ? "font-medium text-destructive" : n > max * 0.9 ? "text-amber-600" : "text-muted-foreground")}>
      {n.toLocaleString()}/{max.toLocaleString()}
    </span>
  )
}

/** A finished video, full screen from the right: watch it on the left, edit and publish it on the right. */
export function ContentDetail({
  item,
  channels,
  onClose,
  onChanged,
  onDeleted,
}: {
  item: Content | null
  channels: Channel[]
  onClose: () => void
  onChanged: (c: Content) => void
  onDeleted: (id: string) => void
}) {
  const [draft, setDraft] = useState<Draft | null>(item ? toDraft(item) : null)
  const [when, setWhen] = useState("")
  // Safari's date box doesn't always tell React about a picked date, so the box itself is read when it matters
  const whenRef = useRef<HTMLInputElement>(null)
  const pickedWhen = () => whenRef.current?.value || when
  const [thumbOpen, setThumbOpen] = useState(false)
  const [saving, setSaving] = useState(false)
  const [pane, setPane] = useState<Pane>("details")

  useEffect(() => {
    setDraft(item ? toDraft(item) : null)
    setWhen(item?.scheduled_at ? toLocalInput(item.scheduled_at) : "")
  }, [item?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  const posts = useApi(() => (item ? api.analyticsForContent(item.id) : Promise.resolve([])), [item?.id, item?.youtube_video_id])

  const dirty = !!item && !!draft && (
    draft.title !== item.title ||
    draft.description !== item.description ||
    draft.tags !== item.tags.join(", ") ||
    draft.notes !== item.notes ||
    draft.published_url !== (item.published_url ?? ""))
  const canSave = dirty && !saving && !!draft?.title.trim() && (draft?.title.length ?? 0) <= 100

  const patch = async (p: Parameters<typeof api.updateContent>[1], msg?: string) => {
    if (!item) return
    try {
      const c = await api.updateContent(item.id, p)
      onChanged(c)
      if (msg) toast.success(msg)
      return c
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  // a picked time is saved right away (no separate Schedule click needed); past times are refused
  const saveWhen = async (value: string, msg?: string) => {
    if (!item || !value) return
    const at = new Date(value)
    if (Number.isNaN(at.getTime())) return
    if (at.getTime() < Date.now() + 60_000) {
      toast.error("That time has already passed. Pick a time in the future")
      return
    }
    if (item.scheduled_at && new Date(item.scheduled_at).getTime() === at.getTime() && item.status === "scheduled") return
    return patch({ scheduled_at: at.toISOString() }, msg ?? `Scheduled for ${at.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}`)
  }

  const save = async () => {
    if (!draft || !canSave) return
    setSaving(true)
    const c = await patch(
      {
        title: draft.title.trim(),
        description: draft.description,
        tags: splitTags(draft.tags),
        notes: draft.notes,
        published_url: draft.published_url.trim() || undefined,
      },
      "Saved",
    )
    setSaving(false)
    if (c) setDraft(toDraft(c))
  }

  // ⌘S / Ctrl+S saves
  useEffect(() => {
    if (!item) return
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") {
        e.preventDefault()
        save()
      }
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  })

  if (!item || !draft) return <Sheet open={false} />

  const copy = (text: string, what: string) => {
    navigator.clipboard?.writeText(text)
    toast(`${what} copied`)
  }

  const downloadText = () => {
    const blob = new Blob([`${draft.title}\n\n${draft.description}\n\nTags: ${draft.tags}\n`], { type: "text/plain" })
    const a = document.createElement("a")
    a.href = URL.createObjectURL(blob)
    a.download = `${draft.title.replace(/[^\w\- ]+/g, "").trim() || "video"}.txt`
    a.click()
    URL.revokeObjectURL(a.href)
  }

  const remove = async () => {
    try {
      await api.deleteContent(item.id)
      onDeleted(item.id)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  const mood = item.mood_id ? moodById(item.mood_id) : null
  const channel = channels.find((c) => c.id === item.channel_id) ?? null
  const short = item.kind.endsWith("_short")
  const tags = splitTags(draft.tags)
  const tagChars = tags.join(",").length
  const st = CONTENT_STATUS[item.status]

  const close = () => {
    if (dirty && !window.confirm("You have unsaved changes to the title, description or tags. Close without saving?")) return
    onClose()
  }

  return (
    <>
      <Sheet open onOpenChange={(o) => !o && close()}>
        <SheetContent showCloseButton={false} className="gap-0 p-0 data-[side=right]:w-full data-[side=right]:sm:max-w-none">
          {/* Header */}
          <header className="relative flex items-center gap-3 border-b px-4 py-3">
            {channel && <div className="absolute inset-x-0 top-0 h-1" style={{ background: channel.color }} />}
            <Button variant="ghost" size="icon" onClick={close} aria-label="Back"><ArrowLeft /></Button>
            <div className={cn("hidden shrink-0 overflow-hidden rounded-md bg-muted sm:block", short ? "aspect-[9/16] h-12" : "aspect-video h-12")}>
              {item.thumbnail_url && <img src={item.thumbnail_url} alt="" className="size-full object-cover" />}
            </div>
            <div className="min-w-0 flex-1">
              <SheetTitle className="truncate text-base">{draft.title || item.title}</SheetTitle>
              <SheetDescription className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs">
                <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 font-medium", st.className)}>
                  <span className={cn("size-1.5 rounded-full", STATUS_DOT[item.status])} /> {st.label}
                </span>
                {channel && (
                  <span className="inline-flex items-center gap-1.5">
                    <span className="size-2 rounded-full" style={{ background: channel.color }} /> {channel.name} · {PLATFORM_LABEL[channel.platform]}
                  </span>
                )}
                <span>{short ? "Short" : "Long video"} · {fmtLength(item.duration_sec)} · {fmtBytes(item.size_bytes)}</span>
                {mood && <span>{mood.emoji} {mood.name}</span>}
              </SheetDescription>
            </div>
            {dirty && <span className="hidden text-xs text-amber-600 md:inline">Unsaved changes</span>}
            <Button onClick={save} disabled={!canSave} title="Save (⌘S)">
              {dirty ? <Save /> : <Check />} {saving ? "Saving…" : dirty ? "Save" : "Saved"}
            </Button>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline" size="icon" aria-label="More actions"><MoreHorizontal /></Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-56">
                {item.video_url && <DropdownMenuItem asChild><a href={item.video_url} download><Download /> Download video</a></DropdownMenuItem>}
                {item.thumbnail_url && <DropdownMenuItem asChild><a href={item.thumbnail_url} download><Download /> Download thumbnail</a></DropdownMenuItem>}
                <DropdownMenuItem onClick={downloadText}><FileText /> Title + description (.txt)</DropdownMenuItem>
                {item.published_url && <DropdownMenuItem asChild><a href={item.published_url} target="_blank" rel="noreferrer"><ExternalLink /> Open published video</a></DropdownMenuItem>}
                <DropdownMenuSeparator />
                <DropdownMenuItem variant="destructive" onClick={remove}><Trash2 /> Move to recycle bin</DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
            <Button variant="ghost" size="icon" onClick={close} aria-label="Close"><X /></Button>
          </header>

          <div className="grid min-h-0 flex-1 lg:grid-cols-[minmax(0,1.25fr)_minmax(420px,1fr)]">
            {/* Left: watch, thumbnail, performance */}
            <div className="min-h-0 space-y-4 overflow-y-auto bg-muted/30 p-4 lg:p-6">
              {item.video_url ? (
                <div className={cn("overflow-hidden rounded-2xl bg-black shadow-sm", short && "mx-auto max-w-sm")}>
                  <video key={`video-${item.id}`} src={item.video_url} poster={item.thumbnail_url ?? undefined} controls preload="none"
                    className={cn("w-full", short ? "aspect-[9/16]" : "aspect-video")} />
                </div>
              ) : (
                <div className="flex aspect-video items-center justify-center rounded-2xl border border-dashed text-sm text-muted-foreground">No video file</div>
              )}

              <div className="grid gap-4 xl:grid-cols-2">
                <Section icon={Palette} tint="bg-violet-500/15 text-violet-600 dark:text-violet-300" title="Thumbnail"
                  aside={
                    <span className={cn("rounded-full px-2 py-0.5 text-[11px]", item.thumbnail_spec ? "bg-violet-500/15 text-violet-700 dark:text-violet-300" : "bg-amber-500/15 text-amber-700 dark:text-amber-300")}>
                      {item.thumbnail_spec ? "Designed" : "Auto"}
                    </span>
                  }>
                  <button type="button" onClick={() => setThumbOpen(true)} disabled={item.upload_status === "uploading"}
                    className="group relative block w-full overflow-hidden rounded-xl border bg-muted disabled:cursor-not-allowed">
                    {item.thumbnail_url ? (
                      <img src={item.thumbnail_url} alt="Thumbnail" className={cn("w-full object-cover transition-transform group-hover:scale-[1.02]", short ? "mx-auto aspect-[9/16] max-w-[220px]" : "aspect-video")} />
                    ) : (
                      <div className="flex aspect-video items-center justify-center"><ImageIcon className="size-6 text-muted-foreground" /></div>
                    )}
                    <span className="absolute inset-0 flex items-center justify-center bg-black/0 opacity-0 transition group-hover:bg-black/40 group-hover:opacity-100">
                      <span className="flex items-center gap-1.5 rounded-full bg-white px-3 py-1.5 text-sm font-medium text-black"><Palette className="size-4" /> Open designer</span>
                    </span>
                  </button>
                  <p className="mt-2 text-xs text-muted-foreground">
                    {item.thumbnail_spec ? "Your design — it's uploaded with the video." : "Made automatically. A designed one usually gets more clicks."}
                  </p>
                </Section>

                <Section icon={ChartLine} tint="bg-sky-500/15 text-sky-600 dark:text-sky-300" title="Performance">
                  {posts.data && posts.data.length > 0 ? (
                    <div className="space-y-2">
                      {posts.data.map((p) => (
                        <Link key={p.id} to={`/analytics/videos/${p.id}`}
                          className="flex items-center justify-between rounded-xl border p-3 text-sm transition-colors hover:bg-accent">
                          <span>{PLATFORM_LABEL[p.platform]}</span>
                          <span className="font-semibold tabular-nums">{p.views.toLocaleString()} <span className="font-normal text-muted-foreground">views →</span></span>
                        </Link>
                      ))}
                    </div>
                  ) : (
                    <p className="text-sm text-muted-foreground">Views show up here once it's posted and stats are synced.</p>
                  )}
                </Section>
              </div>

              {item.tracklist.length > 0 && (
                <Section icon={ListMusic} tint="bg-pink-500/15 text-pink-600 dark:text-pink-300" title={`Tracklist · ${item.tracklist.length}`}
                  aside={
                    <Button variant="ghost" size="xs" onClick={async () => {
                      const c = await api.syncContentTracklist(item.id)
                      onChanged(c)
                      setDraft({ ...draft, description: c.description })
                      toast.success("Tracklist timestamps synced to the render")
                    }}><ListRestart /> Sync to description</Button>
                  }>
                  <ol className="max-h-80 divide-y overflow-y-auto rounded-xl border text-sm">
                    {item.tracklist.map((t, i) => (
                      <li key={i} className="flex gap-3 px-3 py-1.5">
                        <span className="w-14 shrink-0 text-muted-foreground tabular-nums">{fmtLength(t.start_sec)}</span>
                        <span className="truncate">{t.title}</span>
                      </li>
                    ))}
                  </ol>
                </Section>
              )}
            </div>

            {/* Right: details, publishing, files */}
            <div className="flex min-h-0 flex-col border-l">
              <nav className="flex gap-1 border-b px-3">
                {([["details", "Details", Type], ["publish", "Publish", Send], ["files", "Files", Download]] as const).map(([k, label, Icon]) => (
                  <button key={k} type="button" onClick={() => setPane(k)}
                    className={cn("flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-sm transition-colors",
                      pane === k ? "border-primary font-medium text-foreground" : "border-transparent text-muted-foreground hover:text-foreground")}>
                    <Icon className="size-4" /> {label}
                    {k === "details" && dirty && <span className="size-1.5 rounded-full bg-amber-500" />}
                    {k === "publish" && item.publish?.problem && <span className="size-1.5 rounded-full bg-destructive" />}
                  </button>
                ))}
              </nav>

              <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4 lg:p-5">
                {pane === "details" && (
                  <>
                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <Label htmlFor="c-title" className="flex items-center gap-1.5"><Type className="size-3.5 text-muted-foreground" /> Title</Label>
                        <div className="flex items-center gap-2">
                          <Count n={draft.title.length} max={100} />
                          <Button variant="ghost" size="icon-xs" aria-label="Copy title" onClick={() => copy(draft.title, "Title")}><Copy /></Button>
                        </div>
                      </div>
                      <Input id="c-title" value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} className="text-base font-medium" />
                    </div>

                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <Label htmlFor="c-desc" className="flex items-center gap-1.5"><FileText className="size-3.5 text-muted-foreground" /> Description</Label>
                        <div className="flex items-center gap-2">
                          <Count n={draft.description.length} max={5000} />
                          <Button variant="ghost" size="icon-xs" aria-label="Copy description" onClick={() => copy(draft.description, "Description")}><Copy /></Button>
                        </div>
                      </div>
                      <Textarea id="c-desc" value={draft.description} onChange={(e) => setDraft({ ...draft, description: e.target.value })}
                        className="min-h-72 font-mono text-xs leading-relaxed" />
                    </div>

                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <Label htmlFor="c-tags" className="flex items-center gap-1.5"><Hash className="size-3.5 text-muted-foreground" /> Tags</Label>
                        <div className="flex items-center gap-2">
                          <Count n={tagChars} max={500} />
                          <Button variant="ghost" size="icon-xs" aria-label="Copy tags" onClick={() => copy(draft.tags, "Tags")}><Copy /></Button>
                        </div>
                      </div>
                      <Input id="c-tags" value={draft.tags} onChange={(e) => setDraft({ ...draft, tags: e.target.value })} placeholder="e.g. lofi, study music — separate with commas" />
                      {tags.length > 0 && (
                        <div className="flex flex-wrap gap-1.5">
                          {tags.map((t, i) => (
                            <span key={`${t}-${i}`} className="inline-flex items-center gap-1 rounded-full bg-primary/10 py-0.5 pr-1 pl-2.5 text-xs text-primary">
                              {t}
                              <button type="button" aria-label={`Remove ${t}`} className="rounded-full p-0.5 hover:bg-primary/20"
                                onClick={() => setDraft({ ...draft, tags: tags.filter((_, j) => j !== i).join(", ") })}>
                                <X className="size-3" />
                              </button>
                            </span>
                          ))}
                        </div>
                      )}
                    </div>

                    <div className="space-y-2">
                      <Label htmlFor="c-notes" className="flex items-center gap-1.5"><NotebookPen className="size-3.5 text-muted-foreground" /> Notes <span className="font-normal text-muted-foreground">· only you see these</span></Label>
                      <Textarea id="c-notes" value={draft.notes} onChange={(e) => setDraft({ ...draft, notes: e.target.value })} placeholder="e.g. ideas, performance notes, to-dos" className="min-h-20 text-sm" />
                    </div>
                  </>
                )}

                {pane === "publish" && (
                  <>
                    <Section icon={CalendarClock} tint="bg-indigo-500/15 text-indigo-600 dark:text-indigo-300" title="Where and when">
                      <div className="space-y-4">
                        <div className="space-y-2">
                          <Label>Channel</Label>
                          <div className="flex gap-2">
                            <Select
                              value={item.channel_id ?? "none"}
                              onValueChange={(v) => patch({ channel_id: v === "none" ? null : v }, v === "none" ? "Unassigned" : "Channel assigned")}
                              disabled={!!item.youtube_video_id}
                            >
                              <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                              <SelectContent>
                                <SelectItem value="none">No channel</SelectItem>
                                {channels.map((c) => (
                                  <SelectItem key={c.id} value={c.id}>
                                    <span className="size-2 rounded-full" style={{ background: c.color }} /> {c.name} · {PLATFORM_LABEL[c.platform]}
                                  </SelectItem>
                                ))}
                              </SelectContent>
                            </Select>
                            <Button
                              variant="outline"
                              disabled={!item.channel_id}
                              title="Apply the channel's title template, description footer and default tags"
                              onClick={async () => {
                                try {
                                  const c = await api.applyChannelDefaults(item.id)
                                  onChanged(c)
                                  setDraft(toDraft(c))
                                  toast.success("Channel defaults applied")
                                } catch (e) {
                                  toast.error((e as Error).message)
                                }
                              }}
                            >
                              Apply channel style
                            </Button>
                          </div>
                        </div>

                        <div className="space-y-2">
                          <Label>Status</Label>
                          <div className="flex flex-wrap gap-1.5">
                            {STATUS_ORDER.map((s) => (
                              <button key={s} type="button"
                                onClick={() => {
                                  if (s === item.status) return
                                  if (s === "scheduled" && pickedWhen() && !item.scheduled_at) return void saveWhen(pickedWhen())
                                  if (s === "scheduled" && !item.scheduled_at) return toast("Pick a publish date below to schedule")
                                  patch({ status: s }, `Marked ${CONTENT_STATUS[s].label.toLowerCase()}`)
                                }}
                                className={cn("inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm transition-colors",
                                  item.status === s ? cn(CONTENT_STATUS[s].className, "border-transparent font-medium") : "hover:bg-accent")}>
                                <span className={cn("size-1.5 rounded-full", STATUS_DOT[s])} /> {CONTENT_STATUS[s].label}
                              </button>
                            ))}
                          </div>
                        </div>

                        <div className="space-y-2">
                          <Label htmlFor="c-when">Publish date</Label>
                          <div className="flex gap-2">
                            <Input id="c-when" ref={whenRef} type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)}
                              onInput={(e) => setWhen((e.target as HTMLInputElement).value)}
                              onBlur={(e) => saveWhen(e.target.value)} onKeyDown={(e) => e.key === "Enter" && saveWhen(pickedWhen())} />
                            <Button variant="outline" onClick={() => {
                              const v = pickedWhen()
                              if (!v) return toast("Fill in the whole date and time first (day, month, year, hour and minute)")
                              void saveWhen(v, "Scheduled")
                            }}>
                              <CalendarClock /> Schedule
                            </Button>
                          </div>
                          <PublishLine c={item} onChanged={onChanged} />
                          {item.scheduled_at && (
                            <button type="button" className="text-xs text-muted-foreground underline"
                              onClick={() => (setWhen(""), patch({ clear_schedule: true }, "Schedule cleared"))}>
                              Clear schedule
                            </button>
                          )}
                        </div>

                        {item.status === "published" && (
                          <div className="space-y-2">
                            <Label htmlFor="c-url">Published link</Label>
                            <div className="flex gap-2">
                              <Input id="c-url" placeholder="e.g. https://youtube.com/watch?v=…" value={draft.published_url} onChange={(e) => setDraft({ ...draft, published_url: e.target.value })} />
                              {item.published_url && (
                                <Button variant="outline" size="icon" asChild aria-label="Open published video">
                                  <a href={item.published_url} target="_blank" rel="noreferrer"><ExternalLink /></a>
                                </Button>
                              )}
                            </div>
                          </div>
                        )}
                      </div>
                    </Section>

                    <PublishSection key={`publish-${item.id}`} item={item} channel={channel} onChanged={onChanged} />
                    <SocialPublish key={`social-${item.id}`} item={item} channels={channels} onChanged={onChanged} />
                  </>
                )}

                {pane === "files" && (
                  <div className="space-y-2">
                    {([
                      item.video_url && { icon: SquarePlay, tint: "bg-red-500/15 text-red-600", label: "Video", meta: `${fmtBytes(item.size_bytes)} · MP4`, href: item.video_url },
                      item.audio_url && { icon: ListMusic, tint: "bg-pink-500/15 text-pink-600", label: "Audio", meta: "M4A", href: item.audio_url },
                      item.thumbnail_url && { icon: ImageIcon, tint: "bg-violet-500/15 text-violet-600", label: "Thumbnail", meta: short ? "1080×1920 JPEG" : "1280×720 JPEG", href: item.thumbnail_url },
                    ].filter(Boolean) as { icon: typeof Film; tint: string; label: string; meta: string; href: string }[]).map((f) => (
                      <a key={f.label} href={f.href} download className="flex items-center gap-3 rounded-xl border p-3 transition-colors hover:bg-accent">
                        <span className={cn("flex size-9 items-center justify-center rounded-lg", f.tint)}><f.icon className="size-4" /></span>
                        <span className="flex-1"><span className="block text-sm font-medium">{f.label}</span><span className="text-xs text-muted-foreground">{f.meta}</span></span>
                        <Download className="size-4 text-muted-foreground" />
                      </a>
                    ))}
                    <button type="button" onClick={downloadText} className="flex w-full items-center gap-3 rounded-xl border p-3 text-left transition-colors hover:bg-accent">
                      <span className="flex size-9 items-center justify-center rounded-lg bg-emerald-500/15 text-emerald-600"><FileText className="size-4" /></span>
                      <span className="flex-1"><span className="block text-sm font-medium">Title + description</span><span className="text-xs text-muted-foreground">Text file, for posting by hand</span></span>
                      <Download className="size-4 text-muted-foreground" />
                    </button>
                    <p className="pt-2 text-xs text-muted-foreground">
                      Rendered {new Date(item.created_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}
                      {item.tracklist.length ? ` · ${item.tracklist.length} tracks` : ""}
                    </p>
                  </div>
                )}
              </div>
            </div>
          </div>
        </SheetContent>
      </Sheet>

      <ThumbnailEditor open={thumbOpen} item={item} channel={channel} onClose={() => setThumbOpen(false)} onSaved={onChanged} />
    </>
  )
}
