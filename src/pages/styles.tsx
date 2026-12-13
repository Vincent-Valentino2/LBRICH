import { useMemo, useState } from "react"
import { Pencil, Plus, Trash2 } from "lucide-react"
import { toast } from "sonner"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { PageHeader } from "@/components/layout/app-layout"
import { Link } from "react-router-dom"
import { api, useApi, type ImageStyle } from "@/lib/api"

type Draft = Omit<ImageStyle, "id" | "builtin">
const EMPTY: Draft = { name: "", category: "Custom", prompt_template: "{subject}, ", negative: "", aspect_ratio: "16:9" }

export function StylesPage() {
  const styles = useApi(() => api.styles(), [])
  const channels = useApi(() => api.channels(), [])
  const usedBy = (id: string) => channels.data?.filter((c) => c.image_style_id === id) ?? []
  const [editing, setEditing] = useState<{ id?: string; draft: Draft } | null>(null)
  const [filter, setFilter] = useState("All")

  const categories = useMemo(() => ["All", ...new Set((styles.data ?? []).map((s) => s.category))], [styles.data])
  const list = (styles.data ?? []).filter((s) => filter === "All" || s.category === filter)

  const save = async () => {
    if (!editing) return
    try {
      if (editing.id) await api.updateStyle(editing.id, editing.draft)
      else await api.createStyle(editing.draft)
      toast.success("Style saved")
      setEditing(null)
      styles.refresh()
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  return (
    <>
      <PageHeader
        title="Image styles"
        description="How Flow draws pictures. Each channel picks one style; {subject} is replaced with what each picture shows."
        actions={
          <Button onClick={() => setEditing({ draft: EMPTY })}>
            <Plus /> New style
          </Button>
        }
      />
      <Card className="mb-4 gap-1 py-3">
        <CardContent className="px-4 text-sm text-muted-foreground">
          <span className="font-medium text-foreground">Where these are used:</span> Lo-fi scene backgrounds and channel banners, using
          the style picked on each <Link to="/channels" className="underline">channel</Link>. Explainer pictures use their own per-channel
          look, tested in the <Link to="/explainers/style-lab" className="underline">Explainer style lab</Link>.
        </CardContent>
      </Card>
      {styles.error && <p className="mb-4 text-sm text-destructive">{styles.error}</p>}
      <div className="mb-4 flex flex-wrap gap-1.5">
        {categories.map((c) => (
          <Button key={c} size="sm" variant={filter === c ? "default" : "outline"} onClick={() => setFilter(c)}>
            {c}
          </Button>
        ))}
      </div>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {list.map((s) => (
          <Card key={s.id}>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                {s.name}
                <Badge variant="secondary">{s.category}</Badge>
              </CardTitle>
              <CardDescription>
                {s.aspect_ratio}{s.builtin ? " · built-in" : " · custom"}
                {usedBy(s.id).length > 0 && <> · used by {usedBy(s.id).map((c) => c.name).join(", ")}</>}
              </CardDescription>
            </CardHeader>
            <CardContent>
              <p className="line-clamp-4 rounded-lg bg-muted p-2 font-mono text-xs text-muted-foreground">{s.prompt_template}</p>
            </CardContent>
            <CardFooter className="gap-2">
              <Button
                size="sm"
                variant="outline"
                onClick={() => setEditing({ id: s.id, draft: { name: s.name, category: s.category, prompt_template: s.prompt_template, negative: s.negative, aspect_ratio: s.aspect_ratio } })}
              >
                <Pencil /> Edit
              </Button>
              {!s.builtin && (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={async () => {
                    await api.deleteStyle(s.id)
                    styles.refresh()
                  }}
                >
                  <Trash2 /> Delete
                </Button>
              )}
            </CardFooter>
          </Card>
        ))}
      </div>

      <Dialog open={!!editing} onOpenChange={(o) => !o && setEditing(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{editing?.id ? "Edit style" : "New style"}</DialogTitle>
            <DialogDescription>Use {"{subject}"} where the scene description should go.</DialogDescription>
          </DialogHeader>
          {editing && (
            <div className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="st-name">Name</Label>
                  <Input id="st-name" value={editing.draft.name} onChange={(e) => setEditing({ ...editing, draft: { ...editing.draft, name: e.target.value } })} />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="st-cat">Category</Label>
                  <Input id="st-cat" value={editing.draft.category} onChange={(e) => setEditing({ ...editing, draft: { ...editing.draft, category: e.target.value } })} />
                </div>
              </div>
              <div className="space-y-2">
                <Label htmlFor="st-tpl">Prompt template</Label>
                <Textarea id="st-tpl" className="min-h-28 font-mono text-xs" value={editing.draft.prompt_template} onChange={(e) => setEditing({ ...editing, draft: { ...editing.draft, prompt_template: e.target.value } })} />
              </div>
              <div className="space-y-2">
                <Label>Default aspect ratio</Label>
                <Select value={editing.draft.aspect_ratio} onValueChange={(v) => setEditing({ ...editing, draft: { ...editing.draft, aspect_ratio: v as Draft["aspect_ratio"] } })}>
                  <SelectTrigger className="w-40"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    {["16:9", "9:16", "1:1", "4:3", "3:4"].map((a) => <SelectItem key={a} value={a}>{a}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
            </div>
          )}
          <DialogFooter>
            <Button onClick={save} disabled={!editing?.draft.name.trim() || (editing?.draft.prompt_template.trim().length ?? 0) < 3}>
              Save style
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
