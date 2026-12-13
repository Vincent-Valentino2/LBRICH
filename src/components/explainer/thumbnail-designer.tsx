import { useEffect, useState } from "react"
import { Check, ExternalLink, ImageIcon, Maximize2, RefreshCw } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { api, useApi, type ExplainerThumbs } from "@/lib/api"
import { cn } from "@/lib/utils"

/** Pick the video's thumbnail from the engine's designs (each drawn from this video's icons and pictures),
 *  and edit the words of the templates that write some, per language. */
export function ThumbnailDesigner({ pid, langs, version }: { pid: string; langs: string[]; version?: string }) {
  const thumbs = useApi(() => api.explainerThumbs(pid), [pid, version])
  const [data, setData] = useState<ExplainerThumbs>()
  const [lang, setLang] = useState(langs[0] ?? "en")
  const [sel, setSel] = useState<string>()
  const [words, setWords] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState<"make" | "pick">()
  const [stamp, setStamp] = useState(0)
  const [full, setFull] = useState(false)

  useEffect(() => { if (thumbs.data) setData(thumbs.data) }, [thumbs.data])
  const current = data?.style ?? data?.default_style
  const style = sel ?? current
  const opt = data?.options.find((o) => o.style === style)
  const drawn = data?.options.filter((o) => Object.values(o.urls).some(Boolean)) ?? []
  const bust = (u?: string | null) => (u ? `${u}?v=${stamp}` : undefined)

  useEffect(() => {
    if (opt) setWords(Object.fromEntries(langs.map((l) => [l, opt.words[l] ?? ""])))
  }, [opt?.style]) // eslint-disable-line react-hooks/exhaustive-deps

  const make = async () => {
    setBusy("make")
    try {
      setData(await api.makeExplainerThumbs(pid))
      setStamp(Date.now())
      toast.success("All thumbnail designs drawn")
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setBusy(undefined)
    }
  }
  const pick = async () => {
    if (!style) return
    setBusy("pick")
    try {
      setData(await api.pickExplainerThumb(pid, style, words))
      setSel(undefined)
      setStamp(Date.now())
      toast.success("Thumbnail set: this video's Content items use it")
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setBusy(undefined)
    }
  }

  // the one in use: show the thumbnail actually made for the video (the option drawing can be an older draft)
  const big = (style === current ? data?.chosen[lang] : undefined) ?? opt?.urls[lang]

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-2">
        <CardTitle className="flex items-center gap-2 text-base"><ImageIcon className="size-4" /> Thumbnail</CardTitle>
        <div className="flex items-center gap-1">
          {langs.map((l) => (
            <Button key={l} size="sm" variant={lang === l ? "default" : "outline"} onClick={() => setLang(l)}>{l.toUpperCase()}</Button>
          ))}
          <Button size="sm" variant="outline" onClick={make} disabled={!!busy}>
            <RefreshCw className={cn(busy === "make" && "animate-spin")} /> {drawn.length ? "Redraw designs" : "Draw designs"}
          </Button>
        </div>
      </CardHeader>
      <CardContent className="grid gap-4 px-4 lg:grid-cols-[3fr_2fr]">
        <div className="space-y-2">
          {big ? (
            <button type="button" onClick={() => setFull(true)} title="See it full size (1280×720)"
              className="group relative block w-full overflow-hidden rounded-xl border">
              <img src={bust(big)} alt="" className="aspect-video w-full object-contain" />
              <span className="absolute right-2 bottom-2 flex items-center gap-1 rounded-md bg-black/60 px-2 py-1 text-xs text-white opacity-80 group-hover:opacity-100">
                <Maximize2 className="size-3.5" /> Full size
              </span>
            </button>
          ) : (
            <div className="grid aspect-video place-items-center rounded-xl border border-dashed text-sm text-muted-foreground">
              Draw the designs to see this video's thumbnails
            </div>
          )}
          {opt && (
            <div className="flex flex-wrap items-end gap-2">
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium">
                  {opt.label}
                  {style === current && <span className="ml-2 text-xs text-muted-foreground">in use</span>}
                </p>
                {opt.writes && (
                  <div className="mt-1 grid gap-1 sm:grid-cols-2">
                    {langs.map((l) => (
                      <Input key={l} value={words[l] ?? ""} placeholder={`Words (${l.toUpperCase()}), empty = default`}
                        onChange={(e) => setWords({ ...words, [l]: e.target.value })} />
                    ))}
                  </div>
                )}
              </div>
              <Button onClick={pick} disabled={!!busy || !style}><Check /> {style === current ? "Update" : "Use this one"}</Button>
            </div>
          )}
        </div>
        <div className="grid max-h-[420px] auto-rows-max grid-cols-2 content-start gap-2 overflow-y-auto pr-1">
          {(drawn.length ? drawn : data?.options ?? []).map((o) => (
            <button key={o.style} onClick={() => setSel(o.style)}
              className={cn("overflow-hidden rounded-lg border text-left transition", o.style === style ? "ring-2 ring-primary" : "hover:border-primary/50")}>
              {o.urls[lang] ? <img src={bust(o.urls[lang])} alt="" loading="lazy" className="aspect-video w-full object-contain" />
                : <div className="aspect-video w-full bg-muted" />}
              <p className="truncate px-2 py-1 text-xs">{o.label}{o.style === current && " ✓"}</p>
            </button>
          ))}
        </div>
      </CardContent>
      <Dialog open={full && !!big} onOpenChange={setFull}>
        <DialogContent className="w-[min(1296px,94vw)] max-w-[94vw] gap-2 p-2 sm:max-w-[94vw]">
          <DialogTitle className="sr-only">Thumbnail, full size</DialogTitle>
          {big && <img src={bust(big)} alt="" className="block aspect-video h-auto max-h-[85vh] w-full rounded-md object-contain" />}
          {big && (
            <a href={bust(big)} target="_blank" rel="noreferrer" className="flex items-center gap-1 px-1 text-xs text-muted-foreground hover:text-foreground">
              <ExternalLink className="size-3.5" /> {opt?.label ?? "Thumbnail"} · 1280×720 · open the file
            </a>
          )}
        </DialogContent>
      </Dialog>
    </Card>
  )
}
