import { useState } from "react"
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom"
import { ChartLine, Plus } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { PageHeader } from "@/components/layout/app-layout"
import { YouTubeAppCard } from "@/components/channels/youtube-app-card"
import { BRAND_COLORS, BrandFields } from "@/components/channels/brand-dialog"
import { BrandCard } from "@/components/channels/brand-status"
import { api, useApi } from "@/lib/api"

export function ChannelsPage() {
  const brands = useApi(() => api.brands(), [])
  const summary = useApi(() => api.brandsSummary(), [])
  const platforms = useApi(() => api.platforms(), [])
  const [params] = useSearchParams()
  const nav = useNavigate()
  const [adding, setAdding] = useState(false)

  // Old links (and sign-in redirects) pointed at /channels?brand=…&tab=…: the brand has its own page now.
  const legacy = params.get("brand")
  if (legacy) {
    const next = new URLSearchParams(params)
    next.delete("brand")
    const tab = next.get("tab")
    if (tab && !["overview", "videos", "projects", "accounts", "analytics", "settings"].includes(tab)) {
      next.set("tab", "accounts")
      next.set("platform", tab)
    }
    return <Navigate to={`/brands/${legacy}?${next.toString()}`} replace />
  }

  const list = brands.data ?? []

  return (
    <>
      <PageHeader
        title="Brands"
        description="Each brand is one identity across YouTube, TikTok, Instagram and Facebook, with its own formats, style and posting goal."
        actions={
          <>
            <Button variant="outline" asChild><Link to="/analytics"><ChartLine /> All analytics</Link></Button>
            <Button onClick={() => setAdding(true)}><Plus /> Add brand</Button>
          </>
        }
      />

      <div className="mb-5"><YouTubeAppCard /></div>

      {brands.error && <p className="mb-4 text-sm text-destructive">{brands.error}</p>}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {list.map((b) => <BrandCard key={b.id} brand={b} s={summary.data?.[b.id]} platforms={platforms.data ?? undefined} />)}
        {brands.data && (
          <button type="button" onClick={() => setAdding(true)}
            className="flex min-h-64 flex-col items-center justify-center gap-2 rounded-xl border border-dashed p-6 text-center text-sm text-muted-foreground transition-colors hover:bg-accent/40">
            <span className="flex size-10 items-center justify-center rounded-full bg-muted"><Plus className="size-5" /></span>
            <span className="font-medium text-foreground">Add a brand</span>
            <span className="max-w-56">One per identity, e.g. “Lofi and Americano”. Then connect its accounts.</span>
          </button>
        )}
      </div>

      <AddBrandDialog
        open={adding}
        onClose={() => setAdding(false)}
        onCreated={(id) => {
          setAdding(false)
          nav(`/brands/${id}?tab=accounts&platform=youtube`)
        }}
      />
    </>
  )
}

function AddBrandDialog({ open, onClose, onCreated }: { open: boolean; onClose: () => void; onCreated: (id: string) => void }) {
  const [name, setName] = useState("")
  const [nicheId, setNicheId] = useState("lofi")
  const [color, setColor] = useState(BRAND_COLORS[0])

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Add brand</DialogTitle>
          <DialogDescription>Name it and pick its format. Next you'll connect YouTube, TikTok, Instagram and Facebook.</DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <BrandFields name={name} setName={setName} nicheId={nicheId} setNicheId={setNicheId} color={color} setColor={setColor} />
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button
            disabled={!name.trim()}
            onClick={async () => {
              try {
                const b = await api.createBrand({ name: name.trim(), niche_id: nicheId, color })
                setName("")
                onCreated(b.id)
              } catch (e) {
                toast.error((e as Error).message)
              }
            }}
          >
            Create brand
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
