import { useState } from "react"
import { CalendarClock } from "lucide-react"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"

const toLocalInput = (d: Date) => {
  const pad = (n: number) => String(n).padStart(2, "0")
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export function ScheduleDialog({
  initial,
  onSchedule,
  disabled,
}: {
  initial?: string
  onSchedule: (iso: string) => void
  disabled?: boolean
}) {
  const [open, setOpen] = useState(false)
  const [value, setValue] = useState(() => {
    const d = initial ? new Date(initial) : new Date(Date.now() + 86_400_000)
    if (!initial) d.setHours(18, 0, 0, 0)
    return toLocalInput(d)
  })

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline" disabled={disabled}>
          <CalendarClock /> Schedule
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Schedule publish</DialogTitle>
          <DialogDescription>The video uploads to its selected platforms at this time.</DialogDescription>
        </DialogHeader>
        <div className="space-y-2">
          <Label htmlFor="when">Publish at</Label>
          <Input id="when" type="datetime-local" value={value} onChange={(e) => setValue(e.target.value)} />
        </div>
        <DialogFooter>
          <Button
            onClick={() => {
              onSchedule(new Date(value).toISOString())
              setOpen(false)
            }}
          >
            Save schedule
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
