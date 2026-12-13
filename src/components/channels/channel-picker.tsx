import { Link } from "react-router-dom"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { PLATFORM_LABEL } from "@/components/channels/channel-dialog"
import type { Channel } from "@/lib/api"

export function ChannelPicker({
  channels,
  value,
  onChange,
  className,
  disabled,
}: {
  channels: Channel[] | null
  value?: string
  onChange: (c: Channel | null) => void
  className?: string
  disabled?: boolean
}) {
  if (channels && channels.length === 0) {
    return (
      <p className="text-xs text-muted-foreground">
        No channels yet — <Link to="/channels" className="underline">add one</Link> to give videos a niche, style and destination.
      </p>
    )
  }
  return (
    <Select value={value ?? "none"} onValueChange={(v) => onChange(channels?.find((c) => c.id === v) ?? null)} disabled={disabled}>
      <SelectTrigger className={className}><SelectValue placeholder="Channel" /></SelectTrigger>
      <SelectContent>
        <SelectItem value="none">No channel</SelectItem>
        {channels?.map((c) => (
          <SelectItem key={c.id} value={c.id}>
            <span className="size-2 rounded-full" style={{ background: c.color }} /> {c.name} · {PLATFORM_LABEL[c.platform]}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}
