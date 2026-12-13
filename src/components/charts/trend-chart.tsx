import { useEffect, useMemo, useRef, useState } from "react"
import { Table2 } from "lucide-react"
import { cn } from "@/lib/utils"

export interface Point {
  day: string
  value: number
}

const compact = new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 })
const fmtDay = (d: string, long = false) =>
  new Date(`${d}T00:00:00`).toLocaleDateString(undefined, long ? { weekday: "short", month: "short", day: "numeric" } : { month: "short", day: "numeric" })

function niceStep(v: number) {
  const p = 10 ** Math.floor(Math.log10(v))
  return ([1, 2, 5, 10].find((x) => x * p >= v) ?? 10) * p
}

/** Axis top and ticks: ~4 even steps, whole numbers when the data is whole (no "1.3 views"). */
function niceAxis(v: number, whole: boolean) {
  let step = v > 0 ? niceStep(v / 4) : 1
  if (whole) step = Math.max(1, Math.ceil(step))
  const top = Math.max(step, Math.ceil(v / step) * step)
  const ticks: number[] = []
  for (let t = 0; t <= top + step / 2; t += step) ticks.push(t)
  return { max: top, ticks }
}

/**
 * Single-series daily trend: 2px line over a faint area, recessive grid,
 * crosshair + tooltip on hover, and a table view for accessibility.
 */
export function TrendChart({
  data,
  label,
  format = (v) => compact.format(v),
  height = 220,
  emptyText = "No data for this period yet",
  note,
}: {
  data: Point[]
  label: string
  format?: (v: number) => string
  height?: number
  emptyText?: string
  note?: string
}) {
  const wrap = useRef<HTMLDivElement>(null)
  const [w, setW] = useState(600)
  const [hover, setHover] = useState<number | null>(null)
  const [table, setTable] = useState(false)

  useEffect(() => {
    const el = wrap.current
    if (!el) return
    const ro = new ResizeObserver(([e]) => setW(Math.max(240, e.contentRect.width)))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const pad = { l: 44, r: 12, t: 12, b: 26 }
  const iw = w - pad.l - pad.r
  const ih = height - pad.t - pad.b
  const { max, ticks } = useMemo(
    () => niceAxis(Math.max(0, ...data.map((d) => d.value)), data.every((d) => Number.isInteger(d.value))),
    [data],
  )
  const empty = data.every((d) => d.value === 0)
  const x = (i: number) => pad.l + (data.length <= 1 ? iw / 2 : (i / (data.length - 1)) * iw)
  const y = (v: number) => pad.t + ih - (v / max) * ih
  const line = data.map((d, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(d.value).toFixed(1)}`).join(" ")
  const area = data.length ? `${line} L${x(data.length - 1)},${pad.t + ih} L${x(0)},${pad.t + ih} Z` : ""
  const xEvery = Math.max(1, Math.ceil(data.length / Math.max(2, Math.floor(iw / 90))))

  const onMove = (e: React.PointerEvent<SVGRectElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    const px = e.clientX - r.left
    const i = Math.round((px / r.width) * (data.length - 1))
    setHover(Math.max(0, Math.min(data.length - 1, i)))
  }

  const h = hover != null ? data[hover] : null

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <div className="text-sm font-medium">{label}</div>
        <button type="button" onClick={() => setTable((t) => !t)} className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
          <Table2 className="size-3.5" /> {table ? "Chart" : "Table"}
        </button>
      </div>
      {table ? (
        <div className="max-h-64 overflow-auto rounded-lg border text-sm">
          <table className="w-full">
            <thead className="sticky top-0 bg-muted text-xs text-muted-foreground">
              <tr><th className="px-3 py-1.5 text-left font-medium">Day</th><th className="px-3 py-1.5 text-right font-medium">{label}</th></tr>
            </thead>
            <tbody>
              {[...data].reverse().map((d) => (
                <tr key={d.day} className="border-t">
                  <td className="px-3 py-1">{fmtDay(d.day, true)}</td>
                  <td className="px-3 py-1 text-right tabular-nums">{format(d.value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div ref={wrap} className="relative" style={{ height }}>
          <svg width={w} height={height} role="img" aria-label={`${label}, daily`}>
            {(empty ? [0] : ticks).map((t) => (
              <g key={t}>
                <line x1={pad.l} x2={w - pad.r} y1={y(t)} y2={y(t)} stroke="var(--border)" strokeWidth={1} />
                {!empty && (
                  <text x={pad.l - 8} y={y(t)} dy="0.32em" textAnchor="end" className="fill-muted-foreground text-[10px] tabular-nums">
                    {format(t)}
                  </text>
                )}
              </g>
            ))}
            {data.map((d, i) =>
              // every xEvery-th day, plus the last day; drop one that would crowd the last label
              (i % xEvery === 0 && data.length - 1 - i >= xEvery * 0.6) || i === data.length - 1 ? (
                <text key={d.day} x={x(i)} y={height - 8} textAnchor={i === 0 ? "start" : i === data.length - 1 ? "end" : "middle"} className="fill-muted-foreground text-[10px]">
                  {fmtDay(d.day)}
                </text>
              ) : null,
            )}
            {!empty && (
              <>
                <path d={area} fill="var(--chart-1)" opacity={0.12} />
                <path d={line} fill="none" stroke="var(--chart-1)" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
              </>
            )}
            {h && hover != null && !empty && (
              <g pointerEvents="none">
                <line x1={x(hover)} x2={x(hover)} y1={pad.t} y2={pad.t + ih} stroke="var(--muted-foreground)" strokeDasharray="3 3" strokeWidth={1} />
                <circle cx={x(hover)} cy={y(h.value)} r={5} fill="var(--chart-1)" stroke="var(--card)" strokeWidth={2} />
              </g>
            )}
            <rect
              x={pad.l}
              y={pad.t}
              width={iw}
              height={ih}
              fill="transparent"
              onPointerMove={onMove}
              onPointerLeave={() => setHover(null)}
            />
          </svg>
          {empty && (
            <div className="pointer-events-none absolute inset-0 flex items-center justify-center text-sm text-muted-foreground">{emptyText}</div>
          )}
          {h && hover != null && !empty && (
            <div
              className={cn("pointer-events-none absolute top-1 rounded-lg border bg-popover px-2.5 py-1.5 text-xs shadow-md")}
              style={{ left: Math.min(w - 150, Math.max(0, x(hover) + 10)) }}
            >
              <div className="text-muted-foreground">{fmtDay(h.day, true)}</div>
              <div className="font-semibold tabular-nums">{format(h.value)} <span className="font-normal text-muted-foreground">{label.toLowerCase()}</span></div>
            </div>
          )}
        </div>
      )}
      {note && <p className="text-[11px] text-muted-foreground">{note}</p>}
    </div>
  )
}

export function Sparkline({ values, width = 96, height = 28 }: { values: number[]; width?: number; height?: number }) {
  if (!values.length || values.every((v) => v === 0)) return <span className="text-xs text-muted-foreground">—</span>
  const max = Math.max(...values) || 1
  const pts = values.map((v, i) => `${((i / Math.max(1, values.length - 1)) * (width - 4) + 2).toFixed(1)},${(height - 2 - (v / max) * (height - 4)).toFixed(1)}`)
  return (
    <svg width={width} height={height} aria-hidden>
      <polyline points={pts.join(" ")} fill="none" stroke="var(--chart-1)" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  )
}
