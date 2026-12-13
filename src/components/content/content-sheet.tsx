import { toast } from "sonner"
import { ContentDetail } from "@/components/content/content-detail"
import { api, useApi } from "@/lib/api"

/** A finished video's details, opened over whatever page you're on (no jump to Finished videos). */
export function ContentSheet({ id, onClose, onChanged }: { id: string | null; onClose: () => void; onChanged?: () => void }) {
  const item = useApi(() => (id ? api.contentItem(id) : Promise.resolve(null)), [id])
  const channels = useApi(() => api.channels(), [])
  return (
    <ContentDetail
      item={id ? (item.data ?? null) : null}
      channels={channels.data ?? []}
      onClose={onClose}
      onChanged={() => onChanged?.()}
      onDeleted={(deleted) => {
        onClose()
        onChanged?.()
        toast("Moved to recycle bin", { action: { label: "Undo", onClick: () => api.restoreContent(deleted).then(() => onChanged?.()) } })
      }}
    />
  )
}
