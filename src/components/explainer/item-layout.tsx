import { useEffect, useMemo, useState } from "react"
import { LayoutGrid, List, Search, Sparkles, ZoomIn } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { api, type ExplainerLayout, type ExplainerProject } from "@/lib/api"
import { cn } from "@/lib/utils"

type Patch = Parameters<typeof api.setExplainerLayout>[1]

/** One line for the step list: "Grouped grid · no icons". */
export function layoutSummary(l?: ExplainerLayout) {
  if (!l) return "One by one"
  const how = l.item_layout === "grouped" ? `Grouped ${l.group_style}` : "One by one"
  const icons = l.item_icons === "all" ? "icons" : l.item_icons === "none" ? "no icons" : `icons for ${l.icon_items.length}`
  return `${how} · ${icons}`
}

/** A row of big choice buttons (only one picked). */
function Choice<T extends string>({ value, options, onPick, disabled }: {
  value: T
  options: { id: T; label: string; hint: string; icon: typeof ZoomIn }[]
  onPick: (v: T) => void
  disabled?: boolean
}) {
  return (
    <div className="grid gap-2 sm:grid-cols-3">
      {options.map((o) => (
        <button key={o.id} type="button" disabled={disabled} onClick={() => o.id !== value && onPick(o.id)} aria-pressed={o.id === value}
          className={cn("flex items-start gap-2.5 rounded-lg border p-3 text-left text-sm transition-colors disabled:opacity-60",
            o.id === value ? "border-primary bg-primary/5 ring-1 ring-primary" : "hover:bg-accent")}>
          <o.icon className={cn("mt-0.5 size-4 shrink-0", o.id === value ? "text-primary" : "text-muted-foreground")} />
          <span><span className="block font-medium">{o.label}</span><span className="text-xs text-muted-foreground">{o.hint}</span></span>
        </button>
      ))}
    </div>
  )
}

/**
 * How items come on screen (zoom into each one, or pages of a grid or list) and which items get icons.
 * Saved at once; pictures, icons and the voice are all kept, so it can be changed back any time.
 */
export function ItemLayoutPanel({ p, disabled, onChanged }: { p: ExplainerProject; disabled?: boolean; onChanged: () => void }) {
  const l = p.layout
  const [saving, setSaving] = useState(false)
  const [picking, setPicking] = useState(false)
  if (!l) return null

  const save = async (patch: Patch, ok?: string) => {
    setSaving(true)
    try {
      await api.setExplainerLayout(p.id, patch)
      if (ok) toast.success(ok)
      onChanged()
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setSaving(false)
    }
  }
  const off = disabled || saving

  return (
    <div className="space-y-4">
      {l.suggest_grouped && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-amber-500/40 bg-amber-500/5 p-3 text-sm">
          <Sparkles className="size-4 shrink-0 text-amber-600" />
          <span className="min-w-0 flex-1">
            {l.items} items is a big list. Zooming into an icon for every one gets long, and {l.items} icons is a lot to find.
            Grouped pages with no icons usually work better.
          </span>
          <Button size="sm" disabled={off} onClick={() => save({ item_layout: "grouped", item_icons: "none" }, "Grouped, no icons. Each item shows its own picture")}>
            Use grouped, no icons
          </Button>
        </div>
      )}

      <div className="space-y-1.5">
        <div className="text-xs font-medium text-muted-foreground">How items come on screen</div>
        <Choice value={l.item_layout} disabled={off} onPick={(v) => save({ item_layout: v })} options={[
          { id: "zoom", label: "Zoom one by one", hint: "Each item gets its own title card, zooming into its icon. Best for short lists.", icon: ZoomIn },
          { id: "grouped", label: "Grouped", hint: `Pages of ${l.page} items with the current one lit up. No zoom. Best for big lists.`, icon: LayoutGrid },
        ]} />
      </div>

      {l.item_layout === "grouped" && (
        <div className="space-y-1.5">
          <div className="text-xs font-medium text-muted-foreground">Each page shows</div>
          <Choice value={l.group_style} disabled={off} onPick={(v) => save({ group_style: v })} options={[
            { id: "grid", label: "A grid", hint: "12 items: picture and name.", icon: LayoutGrid },
            { id: "list", label: "A list", hint: "10 items: number, small picture and name.", icon: List },
          ]} />
        </div>
      )}

      <div className="space-y-1.5">
        <div className="text-xs font-medium text-muted-foreground">Item icons</div>
        <Choice value={l.item_icons} disabled={off} onPick={(v) => v === "some" ? setPicking(true) : save({ item_icons: v })} options={[
          { id: "all", label: "Every item", hint: "A small icon for each item, found or drawn in the Item icons step.", icon: Sparkles },
          { id: "none", label: "No icons", hint: "Each item shows its own first picture, or its name until that's drawn.", icon: LayoutGrid },
          { id: "some", label: "A chosen few", hint: l.item_icons === "some" ? `${l.icon_items.length} picked. Click to change.` : "Only the items you pick, e.g. starters and legendaries.", icon: List },
        ]} />
        {l.item_icons === "some" && <Button size="sm" variant="outline" disabled={off} onClick={() => setPicking(true)}>Change the {l.icon_items.length} picked</Button>}
      </div>

      <IconItemsDialog open={picking} p={p} onClose={() => setPicking(false)}
        onSave={async (ids) => { setPicking(false); await save({ item_icons: ids.length ? "some" : "none", icon_items: ids }, ids.length ? `Icons for ${ids.length} item${ids.length === 1 ? "" : "s"}` : "No icons") }} />
    </div>
  )
}

/** Pick the few items that get an icon. */
function IconItemsDialog({ open, p, onClose, onSave }: { open: boolean; p: ExplainerProject; onClose: () => void; onSave: (ids: string[]) => void }) {
  const items = useMemo(() => p.blocks.filter((b) => b.kind === "item"), [p.blocks])
  const [sel, setSel] = useState<Set<string>>(new Set())
  const [q, setQ] = useState("")
  useEffect(() => { // start from the saved picks each time it opens
    if (open) { setSel(new Set(p.layout?.icon_items ?? [])); setQ("") }
  }, [open]) // eslint-disable-line react-hooks/exhaustive-deps
  const shown = items.filter((b) => `${b.number} ${b.name}`.toLowerCase().includes(q.toLowerCase()))
  const toggle = (id: string) => setSel((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n })

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Which items get an icon?</DialogTitle>
          <DialogDescription>The others show their own first picture. Picked: {sel.size} of {items.length}.</DialogDescription>
        </DialogHeader>
        <div className="relative">
          <Search className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input className="pl-8" placeholder="Search items, e.g. Bulbasaur or 25" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <div className="max-h-80 space-y-0.5 overflow-y-auto rounded-md border p-1">
          {shown.map((b) => (
            <label key={b.id} className="flex cursor-pointer items-center gap-2.5 rounded px-2 py-1.5 text-sm hover:bg-accent">
              <Checkbox checked={sel.has(b.id)} onCheckedChange={() => toggle(b.id)} />
              <span className="w-10 text-xs text-muted-foreground tabular-nums">#{b.number}</span>
              <span className="truncate">{b.name}</span>
            </label>
          ))}
          {!shown.length && <p className="p-3 text-center text-sm text-muted-foreground">No item matches “{q}”.</p>}
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={() => setSel(new Set())} disabled={!sel.size}>Clear</Button>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button onClick={() => onSave([...sel])}>Save</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
