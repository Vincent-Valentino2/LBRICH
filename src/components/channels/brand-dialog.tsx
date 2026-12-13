import { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import { AlertTriangle, ChartLine, Check, LayoutGrid, Link2, Pencil, Plus, RefreshCw, Settings2, Trash2, Unplug, X } from "lucide-react"
import { toast } from "sonner"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { ChannelDialog, EMPTY_CHANNEL, PLATFORM_LABEL } from "@/components/channels/channel-dialog"
import { SocialAppCard } from "@/components/channels/social-app-card"
import { ChannelAnalytics } from "@/pages/analytics-channel"
import { api, useApi, type Brand, type Channel, type ChannelInput, type MetaPage, type PlatformId, type PlatformInfo } from "@/lib/api"
import { NICHES, nicheById } from "@/lib/presets"
import { cn } from "@/lib/utils"

/** The platforms every brand can have an account on, in display order. */
export const BRAND_PLATFORMS: PlatformId[] = ["youtube", "tiktok", "instagram", "facebook"]
export const BRAND_COLORS = ["#6c4df7", "#ff1476", "#00b8e6", "#2fd99a", "#f9a83f", "#e5484d", "#1d1f20"]

export type BrandTab = "overview" | PlatformId | "settings"

/** Accounts of a brand on one platform (YouTube Shorts accounts count as YouTube). */
export const accountsOn = (b: Brand, p: PlatformId) =>
  b.channels.filter((c) => c.platform === p || (p === "youtube" && c.platform === "youtube_shorts"))

export function BrandAvatar({ brand, size = 44 }: { brand: Brand; size?: number }) {
  const avatar = brand.channels.find((c) => c.avatar_url)?.avatar_url
  return avatar ? (
    <img src={avatar} alt="" referrerPolicy="no-referrer" className="shrink-0 rounded-full" style={{ width: size, height: size }} />
  ) : (
    <div
      className="flex shrink-0 items-center justify-center rounded-full font-semibold text-white"
      style={{ width: size, height: size, background: brand.color, fontSize: size / 2.6 }}
    >
      {brand.name.slice(0, 1).toUpperCase()}
    </div>
  )
}

const SHORT: Record<string, string> = { youtube: "YT", tiktok: "TT", instagram: "IG", facebook: "FB" }

/** ✓ connected · ! added but not signed in · ✗ no account. `iconOnly`: a small pill with a tooltip. */
export function PlatformStatus({ brand, platform, platforms, iconOnly }: {
  brand: Brand; platform: PlatformId; platforms?: Record<PlatformId, PlatformInfo>; iconOnly?: boolean
}) {
  const acc = accountsOn(brand, platform)
  const live = acc.some((c) => c.connected || !platforms?.[c.platform]?.upload)
  // ✓ only when signed in (or the platform has no sign-in at all)
  const state = acc.length === 0 ? "none" : live ? "on" : "pending"
  const name = PLATFORM_LABEL[platform].replace(" Reels", "")
  const tip = state === "on" ? `${name}: connected` : state === "pending" ? `${name}: added, not signed in. Click to sign in` : `${name}: no account. Click to add one`
  const cls = cn(
    "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs",
    state === "on" && "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300",
    state === "pending" && "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300",
    state === "none" && "border-dashed text-muted-foreground/70",
  )
  if (iconOnly) {
    return (
      <Tooltip>
        <TooltipTrigger asChild>
          <span className={cn(cls, "px-1.5 text-[10px] font-semibold")}>
            {state === "pending" && <AlertTriangle className="size-2.5" />}{SHORT[platform] ?? name.slice(0, 2)}
          </span>
        </TooltipTrigger>
        <TooltipContent>{tip}</TooltipContent>
      </Tooltip>
    )
  }
  return (
    <span className={cls} title={tip}>
      {state === "on" ? <Check className="size-3" /> : state === "pending" ? <AlertTriangle className="size-3" /> : <X className="size-3" />}
      {name}
    </span>
  )
}

export function BrandDialog({
  brand,
  tab,
  onTab,
  platforms,
  onClose,
  onChanged,
}: {
  brand: Brand | null
  tab: BrandTab
  onTab: (t: BrandTab) => void
  platforms?: Record<PlatformId, PlatformInfo>
  onClose: () => void
  onChanged: () => void
}) {
  const [editing, setEditing] = useState<Channel | null>(null)
  if (!brand) return null

  const nav: { id: BrandTab; label: string; icon?: typeof LayoutGrid }[] = [
    { id: "overview", label: "Overview", icon: LayoutGrid },
    ...BRAND_PLATFORMS.map((p) => ({ id: p as BrandTab, label: PLATFORM_LABEL[p] })),
    { id: "settings", label: "Brand settings", icon: Settings2 },
  ]

  return (
    <>
      <Dialog open onOpenChange={(o) => !o && onClose()}>
        <DialogContent className="flex h-[88vh] max-h-[900px] w-[96vw] max-w-6xl flex-col gap-0 overflow-hidden p-0 sm:max-w-6xl">
          <DialogHeader className="flex-row items-center gap-3 border-b px-5 py-4">
            <BrandAvatar brand={brand} size={40} />
            <div className="min-w-0">
              <DialogTitle className="truncate">{brand.name}</DialogTitle>
              <DialogDescription>{nicheById(brand.niche_id).name} · {brand.channels.length} account{brand.channels.length === 1 ? "" : "s"}</DialogDescription>
            </div>
          </DialogHeader>
          <div className="flex min-h-0 flex-1">
            <nav className="w-48 shrink-0 space-y-1 overflow-y-auto border-r p-2">
              {nav.map((n) => (
                <button
                  key={n.id}
                  type="button"
                  onClick={() => onTab(n.id)}
                  className={cn(
                    "flex w-full items-center gap-2 rounded-md px-2.5 py-2 text-left text-sm transition-colors",
                    tab === n.id ? "bg-accent font-medium" : "hover:bg-accent/60",
                  )}
                >
                  {n.icon ? <n.icon className="size-4" /> : <PlatformDot brand={brand} platform={n.id as PlatformId} platforms={platforms} />}
                  {n.label}
                </button>
              ))}
            </nav>
            <div className="min-w-0 flex-1 overflow-y-auto p-5">
              {tab === "overview" && <Overview brand={brand} platforms={platforms} onTab={onTab} />}
              {BRAND_PLATFORMS.includes(tab as PlatformId) && (
                <PlatformPanel
                  key={tab}
                  brand={brand}
                  platform={tab as PlatformId}
                  info={platforms?.[tab as PlatformId]}
                  onEdit={setEditing}
                  onChanged={onChanged}
                />
              )}
              {tab === "settings" && <BrandSettings brand={brand} onChanged={onChanged} onDeleted={onClose} />}
            </div>
          </div>
        </DialogContent>
      </Dialog>
      <ChannelDialog
        open={!!editing}
        channel={editing}
        onClose={() => setEditing(null)}
        onSaved={(c) => {
          setEditing(null)
          onChanged()
          toast.success(`Saved ${c.name}`)
        }}
      />
    </>
  )
}

export function PlatformDot({ brand, platform, platforms }: { brand: Brand; platform: PlatformId; platforms?: Record<PlatformId, PlatformInfo> }) {
  const acc = accountsOn(brand, platform)
  const live = acc.some((c) => c.connected || !platforms?.[c.platform]?.upload)
  return <span className={cn("ml-1 mr-0.5 size-2 rounded-full", acc.length === 0 ? "bg-muted-foreground/30" : live ? "bg-emerald-500" : "bg-amber-500")} />
}

function Overview({ brand, platforms, onTab }: { brand: Brand; platforms?: Record<PlatformId, PlatformInfo>; onTab: (t: BrandTab) => void }) {
  const videos = brand.channels.reduce((n, c) => n + c.content_count, 0)
  const subs = brand.channels.reduce((n, c) => n + Number(c.stats?.subscribers ?? 0), 0)
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
        <Stat label="Accounts" value={`${brand.channels.length} / ${BRAND_PLATFORMS.length}`} />
        <Stat label="Subscribers" value={subs.toLocaleString()} />
        <Stat label="Videos in LBRich" value={String(videos)} />
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        {BRAND_PLATFORMS.map((p) => {
          const acc = accountsOn(brand, p)
          return (
            <Card key={p} className="gap-2 py-4">
              <CardContent className="flex items-center gap-3 px-4">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 font-medium">
                    {PLATFORM_LABEL[p]} <PlatformStatus brand={brand} platform={p} platforms={platforms} />
                  </div>
                  <div className="truncate text-xs text-muted-foreground">
                    {acc.length === 0
                      ? "No account yet"
                      : acc.map((c) => `${c.external_title ?? c.name}${c.stats?.subscribers ? ` · ${Number(c.stats.subscribers).toLocaleString()} subs` : ""}`).join(", ")}
                  </div>
                </div>
                <Button size="sm" variant={acc.length ? "outline" : "default"} onClick={() => onTab(p)}>
                  {acc.length ? "Open" : <><Plus /> Add</>}
                </Button>
              </CardContent>
            </Card>
          )
        })}
      </div>
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" asChild><Link to={`/content?brand=${brand.id}`}>Finished videos for {brand.name}</Link></Button>
        <Button variant="outline" asChild><Link to="/analytics"><ChartLine /> All brands analytics</Link></Button>
      </div>
    </div>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <Card className="gap-1 py-3">
      <CardContent className="px-4">
        <div className="text-xs text-muted-foreground">{label}</div>
        <div className="mt-1 text-xl font-semibold tabular-nums">{value}</div>
      </CardContent>
    </Card>
  )
}

export function PlatformPanel({
  brand,
  platform,
  info,
  onEdit,
  onChanged,
}: {
  brand: Brand
  platform: PlatformId
  info?: PlatformInfo
  onEdit: (c: Channel) => void
  onChanged: () => void
}) {
  const accounts = accountsOn(brand, platform)
  const provider = platform === "tiktok" ? "tiktok" : platform === "youtube" ? null : "meta"
  const apps = useApi(() => api.socialApps(), [])
  const appReady = provider ? !!apps.data?.[provider].configured : true
  const [busy, setBusy] = useState(false)
  const [removing, setRemoving] = useState<Channel | null>(null)
  const [picked, setStatsFor] = useState<string | undefined>()
  const statsFor = accounts.find((c) => c.id === picked)?.id ?? accounts[0]?.id

  const addAccount = async () => {
    setBusy(true)
    try {
      // Copy style and publishing defaults from the brand's first account.
      const t: Partial<Channel> = brand.channels[0] ?? {}
      const input: ChannelInput = { ...EMPTY_CHANNEL }
      for (const k of Object.keys(EMPTY_CHANNEL) as (keyof ChannelInput)[]) {
        if (t[k] !== undefined) (input as unknown as Record<string, unknown>)[k] = t[k]
      }
      const ch = await api.createChannel({ ...input, platform, name: brand.name, niche_id: brand.niche_id, color: brand.color, brand_id: brand.id })
      onChanged()
      toast.success(`${PLATFORM_LABEL[platform]} account added`)
      if (info?.upload && appReady) await connect(ch)
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const connect = async (c: Channel) => {
    try {
      window.location.href = (await api.connectChannel(c.id, `/brands/${brand.id}?tab=accounts&platform=${platform}`)).url
    } catch (e) {
      toast.error((e as Error).message, { duration: 10000 })
    }
  }

  const appCard = provider && <SocialAppCard provider={provider} apps={apps.data ?? null} onSaved={apps.refresh} />

  if (accounts.length === 0) {
    return (
      <div className="space-y-4">
      {appCard}
      <div className="mx-auto max-w-md space-y-3 py-12 text-center">
        <div className="text-lg font-semibold">No {PLATFORM_LABEL[platform]} account yet</div>
        <p className="text-sm text-muted-foreground">
          {info?.upload
            ? `Add it and sign in — ${brand.name} can then upload straight to ${PLATFORM_LABEL[platform]}.`
            : `${info?.note ?? ""} Adding it lets you plan and track ${brand.name}'s posts there.`}
        </p>
        <Button onClick={addAccount} disabled={busy}><Plus /> Add {PLATFORM_LABEL[platform]} account</Button>
      </div>
      </div>
    )
  }

  return (
    <div className="space-y-5">
      {appCard}
      {accounts.map((c) => (
        <Card key={c.id} className="gap-3 py-4">
          <CardContent className="space-y-3 px-4">
            <div className="flex flex-wrap items-center gap-2">
              <div className="min-w-0 flex-1">
                <div className="font-semibold">{c.external_title ?? c.name}</div>
                <div className="text-xs text-muted-foreground">{PLATFORM_LABEL[c.platform]} · {c.content_count} videos in LBRich</div>
              </div>
              {c.connected ? (
                <Badge className="border-0 bg-emerald-500/15 text-emerald-600 dark:text-emerald-300">Connected</Badge>
              ) : info?.upload ? (
                <Badge variant="outline">Not signed in</Badge>
              ) : (
                <Badge variant="outline">Manual posting</Badge>
              )}
            </div>
            {c.stats?.error && (
              <p className="flex gap-1.5 text-xs text-destructive"><AlertTriangle className="size-3.5 shrink-0" /> <span className="[overflow-wrap:anywhere]">{c.stats.error}</span></p>
            )}
            {info?.note && !c.connected && <p className="text-xs text-muted-foreground">{info.note}</p>}
            {provider === "meta" && <MetaPagePicker channel={c} onPicked={onChanged} />}
            <div className="flex flex-wrap gap-2">
              {info?.upload && !c.connected && (
                <Button size="sm" disabled={!appReady} title={appReady ? undefined : "Add the developer app keys above first"} onClick={() => connect(c)}>
                  <Link2 /> Sign in {provider === "meta" ? "with Facebook" : `to ${PLATFORM_LABEL[c.platform]}`}
                </Button>
              )}
              {c.connected && c.platform.startsWith("youtube") && (
                <Button size="sm" asChild><Link to={`/channels/${c.id}/manage`}>Banner, watermark & channel page</Link></Button>
              )}
              <Button size="sm" variant="outline" onClick={() => onEdit(c)}><Pencil /> Style & defaults</Button>
              {c.connected && (
                <Button size="sm" variant="outline" onClick={async () => { await api.refreshChannel(c.id); onChanged() }}><RefreshCw /> Refresh</Button>
              )}
              {c.connected && (
                <Button size="sm" variant="outline" onClick={async () => { await api.disconnectChannel(c.id); onChanged(); toast("Signed out") }}><Unplug /> Sign out</Button>
              )}
              <Button size="sm" variant="ghost" className="text-destructive hover:text-destructive" onClick={() => setRemoving(c)}><Trash2 /> Remove</Button>
            </div>
          </CardContent>
        </Card>
      ))}

      {accounts.length > 1 && (
        <div className="flex flex-wrap gap-1.5">
          {accounts.map((c) => (
            <Button key={c.id} size="sm" variant={statsFor === c.id ? "default" : "outline"} onClick={() => setStatsFor(c.id)}>{c.external_title ?? c.name}</Button>
          ))}
        </div>
      )}
      {statsFor && (
        <section className="space-y-2">
          <h3 className="flex items-center gap-2 text-sm font-medium"><ChartLine className="size-4" /> Analytics</h3>
          <ChannelAnalytics key={statsFor} id={statsFor} embedded />
        </section>
      )}

      <Dialog open={!!removing} onOpenChange={(o) => !o && setRemoving(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Remove this {removing ? PLATFORM_LABEL[removing.platform] : ""} account?</DialogTitle>
            <DialogDescription>
              LBRich forgets the account and its sign-in. Its {removing?.content_count ?? 0} videos stay in Finished videos (unassigned), and nothing is
              deleted on the platform.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setRemoving(null)}>Cancel</Button>
            <Button
              variant="destructive"
              onClick={async () => {
                if (!removing) return
                await api.deleteChannel(removing.id)
                setRemoving(null)
                setStatsFor(undefined)
                onChanged()
                toast("Account removed")
              }}
            >
              Remove account
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}

export function BrandSettings({ brand, onChanged, onDeleted }: { brand: Brand; onChanged: () => void; onDeleted: () => void }) {
  const [name, setName] = useState(brand.name)
  const [nicheId, setNicheId] = useState(brand.niche_id)
  const [color, setColor] = useState(brand.color)
  const [formats, setFormats] = useState<string[]>(brand.formats ?? [brand.niche_id])
  const [goal, setGoal] = useState<{ long?: number; short?: number }>(brand.goal ?? {})
  const [confirmDelete, setConfirmDelete] = useState(false)
  const allFormats = [nicheId, ...formats.filter((f) => f !== nicheId)]
  const dirty = name !== brand.name || nicheId !== brand.niche_id || color !== brand.color ||
    JSON.stringify(allFormats) !== JSON.stringify(brand.formats ?? [brand.niche_id]) || JSON.stringify(goal) !== JSON.stringify(brand.goal ?? {})

  return (
    <div className="max-w-lg space-y-5">
      <BrandFields name={name} setName={setName} nicheId={nicheId} setNicheId={setNicheId} color={color} setColor={setColor} />
      <p className="text-xs text-muted-foreground">The main format and colour apply to every account of this brand.</p>
      <div className="space-y-2">
        <Label>Also makes</Label>
        <div className="flex flex-wrap gap-2">
          {NICHES.filter((n) => n.id !== nicheId).map((n) => {
            const on = formats.includes(n.id)
            return (
              <button key={n.id} type="button" onClick={() => setFormats(on ? formats.filter((f) => f !== n.id) : [...formats, n.id])}
                className={cn("inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm", on ? "border-primary bg-primary/10" : "text-muted-foreground hover:bg-accent")}>
                <n.icon className="size-3.5" /> {n.name} {on && <Check className="size-3.5" />}
              </button>
            )
          })}
        </div>
        <p className="text-xs text-muted-foreground">New projects in these formats can be made for {brand.name}.</p>
      </div>
      <div className="space-y-2">
        <Label>Posting goal per week</Label>
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span className="inline-flex items-center gap-2">
            <Input type="number" min={0} max={50} className="w-20" value={goal.long ?? 0} onChange={(e) => setGoal({ ...goal, long: Math.max(0, Number(e.target.value) || 0) })} /> long videos
          </span>
          <span className="inline-flex items-center gap-2">
            <Input type="number" min={0} max={50} className="w-20" value={goal.short ?? 0} onChange={(e) => setGoal({ ...goal, short: Math.max(0, Number(e.target.value) || 0) })} /> shorts
          </span>
        </div>
        <p className="text-xs text-muted-foreground">Counts what's scheduled or published Monday to Sunday. Leave 0 for no goal.</p>
      </div>
      <Button
        disabled={!dirty || !name.trim()}
        onClick={async () => {
          try {
            await api.updateBrand(brand.id, { name: name.trim(), niche_id: nicheId, color, formats: allFormats, goal })
            onChanged()
            toast.success("Brand saved")
          } catch (e) {
            toast.error((e as Error).message)
          }
        }}
      >
        Save
      </Button>

      <div className="space-y-2 rounded-xl border border-destructive/30 p-4">
        <div className="text-sm font-medium">Delete brand</div>
        <p className="text-xs text-muted-foreground">Removes {brand.name} and its {brand.channels.length} accounts from LBRich. Videos are kept, unassigned.</p>
        <Button variant="destructive" size="sm" onClick={() => setConfirmDelete(true)}><Trash2 /> Delete brand</Button>
      </div>

      <Dialog open={confirmDelete} onOpenChange={setConfirmDelete}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete {brand.name}?</DialogTitle>
            <DialogDescription>
              Its {brand.channels.length} accounts and their sign-ins are removed from LBRich. Nothing is deleted on YouTube, TikTok, Instagram or Facebook,
              and its videos stay in Finished videos.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirmDelete(false)}>Cancel</Button>
            <Button
              variant="destructive"
              onClick={async () => {
                await api.deleteBrand(brand.id)
                setConfirmDelete(false)
                onChanged()
                onDeleted()
                toast("Brand deleted")
              }}
            >
              Delete brand
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}

export function BrandFields({
  name,
  setName,
  nicheId,
  setNicheId,
  color,
  setColor,
}: {
  name: string
  setName: (v: string) => void
  nicheId: string
  setNicheId: (v: string) => void
  color: string
  setColor: (v: string) => void
}) {
  return (
    <>
      <div className="space-y-2">
        <Label htmlFor="brand-name">Brand name</Label>
        <Input id="brand-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Lofi and Americano" />
      </div>
      <div className="space-y-2">
        <Label>Video format</Label>
        <Select value={nicheId} onValueChange={setNicheId}>
          <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent>{NICHES.map((n) => <SelectItem key={n.id} value={n.id}>{n.name}</SelectItem>)}</SelectContent>
        </Select>
      </div>
      <div className="space-y-2">
        <Label>Colour</Label>
        <div className="flex gap-2">
          {BRAND_COLORS.map((c) => (
            <button
              key={c}
              type="button"
              aria-label={`Colour ${c}`}
              onClick={() => setColor(c)}
              className="size-7 rounded-full"
              style={{ background: c, boxShadow: color === c ? `0 0 0 2px var(--background), 0 0 0 4px ${c}` : undefined }}
            />
          ))}
        </div>
      </div>
    </>
  )
}

/** After Facebook sign-in: choose which Page (and its linked Instagram) this account posts to. */
function MetaPagePicker({ channel, onPicked }: { channel: Channel; onPicked: () => void }) {
  const [data, setData] = useState<{ pages: MetaPage[]; page_id: string | null; needs_instagram: boolean } | null>(null)
  useEffect(() => {
    api.metaPages(channel.id).then(setData).catch(() => setData(null))
  }, [channel.id, channel.connected])
  if (!data || data.pages.length === 0) return null
  const usable = data.pages.filter((p) => !data.needs_instagram || p.instagram)
  return (
    <div className="space-y-2 rounded-lg border p-3">
      <div className="text-xs font-medium">{data.needs_instagram ? "Instagram account" : "Facebook Page"} to post to</div>
      {usable.length === 0 && (
        <p className="text-xs text-destructive">None of your Pages has an Instagram professional account linked. Link one in Meta Business Suite, then sign in again.</p>
      )}
      <div className="flex flex-wrap gap-2">
        {usable.map((p) => {
          const label = data.needs_instagram ? `@${p.instagram?.username} (via ${p.name})` : p.name
          const picked = data.page_id === p.id
          return (
            <Button
              key={p.id}
              size="sm"
              variant={picked ? "default" : "outline"}
              onClick={async () => {
                try {
                  await api.pickMetaPage(channel.id, p.id)
                  toast.success(`Using ${label}`)
                  onPicked()
                } catch (e) {
                  toast.error((e as Error).message)
                }
              }}
            >
              {picked && <Check />} {label}
            </Button>
          )
        })}
      </div>
    </div>
  )
}
