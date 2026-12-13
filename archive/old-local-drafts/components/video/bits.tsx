import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"
import { nicheById, PLATFORMS, STATUS_META } from "@/lib/presets"
import type { AspectRatio, Platform, VideoStatus } from "@/types"

export function StatusBadge({ status }: { status: VideoStatus }) {
  const meta = STATUS_META[status]
  return (
    <Badge variant="secondary" className={cn("border-0", meta.className)}>
      {meta.label}
    </Badge>
  )
}

export function PlatformBadge({ platform }: { platform: Platform }) {
  return (
    <Badge variant="outline" className="font-normal">
      {PLATFORMS[platform].name}
    </Badge>
  )
}

export function NicheIcon({ nicheId, className }: { nicheId: string; className?: string }) {
  const niche = nicheById(nicheId)
  return (
    <div
      className={cn(
        "flex size-9 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br text-white",
        niche.gradient,
        className,
      )}
    >
      <niche.icon className="size-4" />
    </div>
  )
}

/** A faux video frame: niche gradient, aspect ratio, and the current caption. */
export function VideoFrame({
  nicheId,
  aspectRatio,
  caption,
  className,
  children,
}: {
  nicheId: string
  aspectRatio: AspectRatio
  caption?: string
  className?: string
  children?: React.ReactNode
}) {
  const niche = nicheById(nicheId)
  return (
    <div
      className={cn(
        "relative overflow-hidden rounded-xl bg-gradient-to-br shadow-sm",
        niche.gradient,
        aspectRatio === "9:16" ? "aspect-[9/16]" : "aspect-video",
        className,
      )}
    >
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_30%_20%,rgba(255,255,255,0.25),transparent_60%)]" />
      <niche.icon className="absolute top-1/2 left-1/2 size-1/4 -translate-1/2 text-white/20" />
      {caption && (
        <div className="absolute inset-x-3 bottom-[18%] text-center">
          <span className="rounded-md bg-black/60 px-2 py-1 text-sm font-bold text-white [box-decoration-break:clone] leading-relaxed">
            {caption}
          </span>
        </div>
      )}
      {children}
    </div>
  )
}
