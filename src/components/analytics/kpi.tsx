import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react"
import { Card, CardContent } from "@/components/ui/card"
import { cn } from "@/lib/utils"

export const compact = new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 })
export const fmtHours = (min: number) => (min === 0 ? "0" : min >= 600 ? compact.format(min / 60) : (min / 60).toFixed(1))

/** YouTube Analytics posts daily numbers 2–3 days late, so fresh views show in totals before they show here. */
export const EXACT_NOTE = "From YouTube Analytics, which reports each day 2–3 days late."
export const fmtDuration = (sec: number) => `${Math.floor(sec / 60)}:${String(Math.round(sec % 60)).padStart(2, "0")}`

export interface KpiValue {
  value: number
  prev: number
  change: number | null
}

export function Change({ change, inverse = false }: { change: number | null | undefined; inverse?: boolean }) {
  if (change == null) return <span className="text-xs text-muted-foreground">no earlier data</span>
  if (Math.abs(change) < 0.005)
    return <span className="inline-flex items-center gap-0.5 text-xs text-muted-foreground"><Minus className="size-3" /> no change</span>
  const up = change > 0
  const good = inverse ? !up : up
  return (
    <span className={cn("inline-flex items-center gap-0.5 text-xs font-medium", good ? "text-emerald-600 dark:text-emerald-400" : "text-red-600 dark:text-red-400")}>
      {up ? <ArrowUpRight className="size-3.5" /> : <ArrowDownRight className="size-3.5" />}
      {up ? "+" : ""}{(change * 100).toFixed(Math.abs(change) < 0.1 ? 1 : 0)}% vs previous
    </span>
  )
}

export function KpiTile({
  label,
  value,
  change,
  icon: Icon,
  hint,
  muted,
}: {
  label: string
  value: string
  change?: number | null
  icon: React.ComponentType<{ className?: string }>
  hint?: string
  muted?: boolean
}) {
  return (
    <Card className="gap-1 py-3">
      <CardContent className="space-y-1 px-4">
        <div className="flex items-center justify-between text-xs text-muted-foreground">
          {label}
          <Icon className="size-3.5" />
        </div>
        <div className={cn("text-2xl font-semibold tabular-nums", muted && "text-muted-foreground")}>{value}</div>
        {hint ? <div className="text-xs text-muted-foreground">{hint}</div> : <Change change={change} />}
      </CardContent>
    </Card>
  )
}
