import { useEffect, useRef, useState } from "react"
import { Link, useParams } from "react-router-dom"
import { AlertTriangle, ArrowLeft, CheckCircle2, ExternalLink, Link2, Loader2, Plus, Save, Trash2, Upload } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Switch } from "@/components/ui/switch"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import { BannerDesigner } from "@/components/channels/banner-designer"
import { api, useApi } from "@/lib/api"

const LANGS: Record<string, string> = { en: "English", id: "Indonesian", es: "Spanish", pt: "Portuguese", fr: "French", de: "German", ja: "Japanese", ko: "Korean", hi: "Hindi", ar: "Arabic", ms: "Malay", th: "Thai", vi: "Vietnamese", tl: "Filipino" }
const COUNTRIES: Record<string, string> = { ID: "Indonesia", US: "United States", GB: "United Kingdom", SG: "Singapore", MY: "Malaysia", PH: "Philippines", AU: "Australia", CA: "Canada", IN: "India", JP: "Japan", KR: "South Korea", DE: "Germany", FR: "France", BR: "Brazil" }

// YouTube stores keywords space-separated, multi-word ones in quotes
const parseKeywords = (s: string) => (s.match(/"[^"]+"|\S+/g) ?? []).map((k) => k.replace(/"/g, ""))
const formatKeywords = (list: string[]) => list.map((k) => k.trim()).filter(Boolean).map((k) => (k.includes(" ") ? `"${k}"` : k)).join(" ")

export function ChannelManagePage() {
  const { id = "" } = useParams()
  const channels = useApi(() => api.channels(), [])
  const ch = channels.data?.find((c) => c.id === id)
  const yt = useApi(() => api.channelYouTube(id), [id])
  const videos = useApi(() => api.analyticsChannel(id, 28), [id])
  const d = yt.data

  const [desc, setDesc] = useState("")
  const [keywords, setKeywords] = useState("")
  const [country, setCountry] = useState("none")
  const [lang, setLang] = useState("none")
  const [trailer, setTrailer] = useState("none")
  const [kids, setKids] = useState(false)
  const [locs, setLocs] = useState<Record<string, { title: string; description: string }>>({})
  const [newLang, setNewLang] = useState("id")
  const [saving, setSaving] = useState(false)
  const wmRef = useRef<HTMLInputElement>(null)
  const [wmTiming, setWmTiming] = useState("offsetFromStart")

  useEffect(() => {
    if (!d) return
    setDesc(d.description ?? "")
    setKeywords(parseKeywords(d.keywords ?? "").join(", "))
    setCountry(d.country ?? "none")
    setLang(d.default_language ?? "none")
    setTrailer(d.unsubscribed_trailer ?? "none")
    setKids(!!d.made_for_kids)
    setLocs(d.localizations ?? {})
  }, [d])

  const reconnect = async () => {
    try {
      window.location.href = (await api.connectChannel(id, `/channels/${id}/manage`)).url
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  const save = async (body: Parameters<typeof api.updateChannelYouTube>[1], msg: string) => {
    setSaving(true)
    try {
      await api.updateChannelYouTube(id, body)
      toast.success(msg)
      yt.refresh()
    } catch (e) {
      toast.error((e as Error).message, { duration: 10000 })
    } finally {
      setSaving(false)
    }
  }

  const nameMismatch = d && ch && d.title !== ch.name

  return (
    <>
      <div className="mb-5 flex flex-wrap items-center gap-3">
        <Button variant="ghost" size="icon" asChild aria-label="Back"><Link to="/channels"><ArrowLeft /></Link></Button>
        {d?.avatar && <img src={d.avatar} alt="" referrerPolicy="no-referrer" className="size-12 rounded-full" />}
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-2xl font-semibold tracking-tight">{ch?.name ?? "Channel"}</h1>
          {d && <p className="text-sm text-muted-foreground">On YouTube: {d.title} · {d.handle}</p>}
        </div>
        {d && <Button variant="outline" size="sm" asChild><a href={`https://www.youtube.com/${d.handle}`} target="_blank" rel="noreferrer"><ExternalLink /> View channel</a></Button>}
      </div>

      {yt.error && <p className="mb-4 rounded-xl border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive">{yt.error}</p>}

      {d && ch && (
        <div className="space-y-4">
          {!d.can_manage && (
            <div className="flex flex-wrap items-center gap-3 rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-sm">
              <AlertTriangle className="size-4 shrink-0 text-amber-500" />
              <span className="flex-1">Reconnect once more to let LBRich change this channel's description, banner and settings (and upload subtitles later).</span>
              <Button size="sm" onClick={reconnect}><Link2 /> Reconnect</Button>
            </div>
          )}

          <div className="grid gap-3 md:grid-cols-2">
            <Card className="gap-2 py-4">
              <CardContent className="space-y-2 px-4 text-sm">
                <div className="font-medium">Name, handle & profile picture</div>
                <p className="text-xs text-muted-foreground">
                  YouTube only lets you change these in Studio.
                  {nameMismatch && <> The YouTube name is <b>“{d.title}”</b> but this channel is <b>“{ch.name}”</b> in LBRich.</>}
                </p>
                <Button size="sm" variant="outline" asChild><a href={d.studio.profile} target="_blank" rel="noreferrer"><ExternalLink /> Edit in YouTube Studio</a></Button>
              </CardContent>
            </Card>
            <Card className="gap-2 py-4">
              <CardContent className="space-y-2 px-4 text-sm">
                <div className="flex items-center gap-1.5 font-medium">
                  {d.long_uploads === "allowed" ? <CheckCircle2 className="size-4 text-emerald-500" /> : <AlertTriangle className="size-4 text-amber-500" />}
                  Videos longer than 15 minutes
                </div>
                <p className="text-xs text-muted-foreground">
                  {d.long_uploads === "allowed"
                    ? "Allowed — this channel is verified."
                    : "Not allowed yet. Verify the channel with a phone code — this also unlocks custom thumbnails."}
                </p>
                {d.long_uploads !== "allowed" && (
                  <Button size="sm" variant="outline" asChild><a href={d.studio.verify} target="_blank" rel="noreferrer"><ExternalLink /> Verify channel</a></Button>
                )}
              </CardContent>
            </Card>
          </div>

          <Tabs defaultValue="details">
            <TabsList>
              <TabsTrigger value="details">Details</TabsTrigger>
              <TabsTrigger value="languages">Languages</TabsTrigger>
              <TabsTrigger value="banner">Banner</TabsTrigger>
              <TabsTrigger value="watermark">Watermark</TabsTrigger>
            </TabsList>

            <TabsContent value="details">
              <Card>
                <CardContent className="space-y-4 px-4">
                  <fieldset disabled={!d.can_manage || saving} className="space-y-4 disabled:opacity-70">
                    <div className="space-y-1.5">
                      <div className="flex justify-between"><Label htmlFor="cm-desc">Description</Label><span className="text-[11px] text-muted-foreground tabular-nums">{desc.length}/1000</span></div>
                      <Textarea id="cm-desc" value={desc} maxLength={1000} onChange={(e) => setDesc(e.target.value)} className="min-h-32" placeholder="What viewers get on this channel, how often you post…" />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="cm-kw">Channel keywords</Label>
                      <Input id="cm-kw" value={keywords} onChange={(e) => setKeywords(e.target.value)} placeholder="lofi, study music, chill beats" />
                    </div>
                    <div className="grid gap-3 sm:grid-cols-3">
                      <div className="space-y-1.5">
                        <Label>Country</Label>
                        <Select value={country} onValueChange={setCountry}>
                          <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                          <SelectContent>
                            <SelectItem value="none">Not set</SelectItem>
                            {Object.entries(COUNTRIES).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}
                          </SelectContent>
                        </Select>
                      </div>
                      <div className="space-y-1.5">
                        <Label>Default language</Label>
                        <Select value={lang} onValueChange={setLang}>
                          <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                          <SelectContent>
                            <SelectItem value="none">Not set</SelectItem>
                            {Object.entries(LANGS).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}
                          </SelectContent>
                        </Select>
                      </div>
                      <div className="space-y-1.5">
                        <Label>Trailer for new visitors</Label>
                        <Select value={trailer} onValueChange={setTrailer}>
                          <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                          <SelectContent>
                            <SelectItem value="none">No trailer</SelectItem>
                            {videos.data?.videos.filter((v) => v.url).map((v) => (
                              <SelectItem key={v.id} value={v.url!.split("/").pop()!}>{v.title}</SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      </div>
                    </div>
                    <label className="flex items-center justify-between rounded-lg border p-3 text-sm">
                      <span><span className="font-medium">Made for kids</span><span className="block text-xs text-muted-foreground">Channel-wide audience setting. Lo-fi and explainers are usually not made for kids.</span></span>
                      <Switch checked={kids} onCheckedChange={setKids} />
                    </label>
                  </fieldset>
                  <Button
                    disabled={!d.can_manage || saving}
                    onClick={() =>
                      save(
                        {
                          description: desc,
                          keywords: formatKeywords(keywords.split(",")),
                          country: country === "none" ? "" : country,
                          default_language: lang === "none" ? "" : lang,
                          unsubscribed_trailer: trailer === "none" ? "" : trailer,
                          made_for_kids: kids,
                        },
                        "Channel details saved on YouTube",
                      )
                    }
                  >
                    {saving ? <Loader2 className="animate-spin" /> : <Save />} Save to YouTube
                  </Button>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value="languages">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Name & description per language</CardTitle>
                  <CardDescription>Viewers whose YouTube is set to that language see these instead. Needs a default language in Details.</CardDescription>
                </CardHeader>
                <CardContent className="space-y-4 px-4">
                  {Object.entries(locs).map(([code, v]) => (
                    <div key={code} className="space-y-2 rounded-xl border p-3">
                      <div className="flex items-center justify-between text-sm font-medium">
                        {LANGS[code] ?? code}
                        <Button variant="ghost" size="icon-sm" aria-label="Remove language" onClick={() => setLocs(({ [code]: _, ...rest }) => rest)}><Trash2 /></Button>
                      </div>
                      <Input value={v.title} onChange={(e) => setLocs({ ...locs, [code]: { ...v, title: e.target.value } })} placeholder="Channel name in this language" />
                      <Textarea value={v.description} maxLength={1000} onChange={(e) => setLocs({ ...locs, [code]: { ...v, description: e.target.value } })} placeholder="Description in this language" />
                    </div>
                  ))}
                  <div className="flex gap-2">
                    <Select value={newLang} onValueChange={setNewLang}>
                      <SelectTrigger className="w-48"><SelectValue /></SelectTrigger>
                      <SelectContent>{Object.entries(LANGS).filter(([k]) => !locs[k]).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
                    </Select>
                    <Button variant="outline" onClick={() => !locs[newLang] && setLocs({ ...locs, [newLang]: { title: ch.name, description: "" } })}><Plus /> Add language</Button>
                  </div>
                  <Button disabled={!d.can_manage || saving} onClick={() => save({ localizations: locs }, "Translations saved on YouTube")}>
                    {saving ? <Loader2 className="animate-spin" /> : <Save />} Save to YouTube
                  </Button>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value="banner">
              <Card>
                <CardContent className="px-4">
                  {d.banner_url && <p className="mb-3 text-xs text-muted-foreground">A banner is set on YouTube. Designing a new one replaces it.</p>}
                  <BannerDesigner channel={ch} saved={d.banner_spec} canApply={d.can_manage} onApplied={yt.refresh} />
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value="watermark">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Branding watermark</CardTitle>
                  <CardDescription>A small image in the corner of your videos; viewers can click it to subscribe. Square PNG/JPG, 150–1920 px, up to 1 MB.</CardDescription>
                </CardHeader>
                <CardContent className="flex flex-wrap items-center gap-3 px-4">
                  <Select value={wmTiming} onValueChange={setWmTiming}>
                    <SelectTrigger className="w-56"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="offsetFromStart">Whole video</SelectItem>
                      <SelectItem value="offsetFromEnd">Last 15 seconds</SelectItem>
                    </SelectContent>
                  </Select>
                  <Button onClick={() => wmRef.current?.click()}><Upload /> Upload watermark</Button>
                  <Button variant="ghost" onClick={async () => { try { await api.removeWatermark(id); toast("Watermark removed") } catch (e) { toast.error((e as Error).message) } }}>
                    <Trash2 /> Remove
                  </Button>
                  <input
                    ref={wmRef}
                    type="file"
                    accept="image/png,image/jpeg"
                    hidden
                    onChange={async (e) => {
                      const f = e.target.files?.[0]
                      e.target.value = ""
                      if (!f) return
                      try {
                        await api.setWatermark(id, f, wmTiming, wmTiming === "offsetFromEnd" ? 15000 : 0, wmTiming === "offsetFromEnd" ? 15000 : undefined)
                        toast.success("Watermark set on YouTube")
                      } catch (err) {
                        toast.error((err as Error).message, { duration: 10000 })
                      }
                    }}
                  />
                </CardContent>
              </Card>
            </TabsContent>
          </Tabs>
        </div>
      )}
    </>
  )
}
