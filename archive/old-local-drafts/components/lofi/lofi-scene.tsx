import { useEffect, useMemo, useState } from "react"
import { Pause, Play } from "lucide-react"
import { cn } from "@/lib/utils"
import { moodById } from "@/lib/lofi"
import type { LoopAnimation, Visualizer } from "@/types"

// Deterministic pseudo-random so particles don't jump on re-render.
const seeded = (i: number, salt = 1) => {
  const x = Math.sin(i * 9301 + salt * 49297) * 233280
  return x - Math.floor(x)
}

export function LofiScene({
  moodId,
  sceneId,
  animation,
  visualizer,
  showClock,
  title,
  nowPlaying,
  className,
  compact,
  paused,
  imageUrl,
}: {
  moodId: string
  sceneId: string
  animation: LoopAnimation
  visualizer: Visualizer
  showClock?: boolean
  title?: string
  nowPlaying?: string
  className?: string
  compact?: boolean
  paused?: boolean
  imageUrl?: string
}) {
  const mood = moodById(moodId)
  const [c1, c2, c3] = mood.colors
  const night = ["sleep", "midnight", "melancholy"].includes(moodId) || sceneId === "bedroom-moon" || sceneId === "night-street"

  return (
    <div
      className={cn("lofi-anim @container relative aspect-video overflow-hidden rounded-[var(--radius)]", className)}
      style={{ background: `linear-gradient(180deg, ${c1} 0%, ${c2} 55%, ${c3} 100%)`, containerType: "size" }}
    >
      <div className={cn("absolute inset-0", paused && "[&_*]:[animation-play-state:paused]")}>
        {imageUrl ? (
          <img src={imageUrl} alt="" className="absolute inset-0 size-full object-cover" />
        ) : (
          <Backdrop sceneId={sceneId} night={night} accent={c3} />
        )}
        <Particles animation={animation} count={compact ? 30 : 70} />
        {visualizer !== "none" && <VisualizerLayer type={visualizer} color={c3} />}
      </div>

      {/* Vignette + grain */}
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_center,transparent_55%,rgba(0,0,0,0.45))]" />

      {!compact && (
        <>
          {title && (
            <div className="absolute top-[6%] left-[4%] max-w-[60%] text-[3.2cqw] leading-tight font-semibold text-white drop-shadow-md" style={{ fontFamily: "var(--font-heading)" }}>
              {title}
            </div>
          )}
          {showClock && <Clock />}
          {nowPlaying && (
            <div className="absolute bottom-[6%] left-[4%] flex items-center gap-[1cqw] rounded-full bg-black/35 px-[1.6cqw] py-[0.6cqw] text-[1.6cqw] text-white backdrop-blur">
              <span className="inline-block size-[1cqw] animate-pulse rounded-full bg-white/90" /> {nowPlaying}
            </div>
          )}
        </>
      )}
    </div>
  )
}

function Clock() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 10_000)
    return () => clearInterval(t)
  }, [])
  return (
    <div className="absolute top-[6%] right-[4%] text-[4cqw] font-light text-white/90 tabular-nums drop-shadow">
      {now.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}
    </div>
  )
}

/** Simple illustrated backdrop: window frame / skyline / horizon per scene. */
function Backdrop({ sceneId, night, accent }: { sceneId: string; night: boolean; accent: string }) {
  const orb = night ? "#f4f1de" : accent
  const indoor = ["desk-window", "city-window", "bedroom-moon", "cabin", "coffee-shop"].includes(sceneId)
  return (
    <svg viewBox="0 0 160 90" preserveAspectRatio="xMidYMid slice" className="absolute inset-0 size-full">
      <circle cx="118" cy="26" r="9" fill={orb} opacity={night ? 0.9 : 0.75} />
      <circle cx="118" cy="26" r="16" fill={orb} opacity="0.12" />
      {/* skyline */}
      <g fill="#000" opacity="0.35">
        {Array.from({ length: 18 }, (_, i) => {
          const w = 6 + seeded(i, 3) * 6
          const h = 12 + seeded(i, 7) * 26
          return <rect key={i} x={i * 9} y={90 - h - (sceneId === "beach-rooftop" ? 12 : 0)} width={w} height={h} />
        })}
      </g>
      {/* lit windows */}
      {night && (
        <g fill="#ffd27a" opacity="0.7">
          {Array.from({ length: 22 }, (_, i) => (
            <rect key={i} x={4 + seeded(i, 11) * 150} y={58 + seeded(i, 13) * 26} width="1.2" height="1.6" />
          ))}
        </g>
      )}
      {sceneId === "beach-rooftop" && <rect x="0" y="78" width="160" height="12" fill={accent} opacity="0.35" />}
      {indoor && (
        <g>
          {/* wall around window */}
          <path d="M0 0H160V90H0Z M22 8H138V70H22Z" fillRule="evenodd" fill="#000" opacity="0.55" />
          <g stroke="#000" strokeOpacity="0.6" strokeWidth="2.2" fill="none">
            <rect x="22" y="8" width="116" height="62" />
            <line x1="80" y1="8" x2="80" y2="70" />
            <line x1="22" y1="39" x2="138" y2="39" />
          </g>
          {/* desk / sill */}
          <rect x="0" y="70" width="160" height="20" fill="#000" opacity="0.6" />
          <rect x="14" y="68" width="132" height="3" rx="1" fill="#000" opacity="0.7" />
          {/* lamp glow + mug + plant */}
          <defs>
            <radialGradient id="lofi-lamp">
              <stop offset="0" stopColor="#ffcf8a" stopOpacity="0.35" />
              <stop offset="1" stopColor="#ffcf8a" stopOpacity="0" />
            </radialGradient>
          </defs>
          <circle cx="30" cy="66" r="18" fill="url(#lofi-lamp)" />
          <rect x="112" y="62" width="6" height="6" rx="1" fill="#000" opacity="0.75" />
          <path d="M44 68c0-6 3-10 6-12M50 68c0-5-1-9 4-13M47 68c-2-4-5-6-8-6" stroke="#000" strokeOpacity="0.75" strokeWidth="1.5" fill="none" />
        </g>
      )}
    </svg>
  )
}

function Particles({ animation, count }: { animation: LoopAnimation; count: number }) {
  const items = useMemo(() => Array.from({ length: count }, (_, i) => i), [count])
  if (animation === "none") return null

  return (
    <div className="pointer-events-none absolute inset-0">
      {items.map((i) => {
        const left = `${seeded(i) * 100}%`
        const delay = `${-seeded(i, 2) * 8}s`
        switch (animation) {
          case "rain":
            return (
              <span
                key={i}
                className="absolute top-0 block h-[6cqh] w-px bg-gradient-to-b from-transparent to-white/60"
                style={{ left, animation: `lofi-fall ${0.6 + seeded(i, 3) * 0.5}s linear infinite`, animationDelay: delay, ["--drift" as string]: "-8px" }}
              />
            )
          case "snow":
            return (
              <span
                key={i}
                className="absolute top-0 block rounded-full bg-white/80"
                style={{
                  left,
                  width: 2 + seeded(i, 4) * 4,
                  height: 2 + seeded(i, 4) * 4,
                  animation: `lofi-fall ${6 + seeded(i, 3) * 6}s linear infinite`,
                  animationDelay: delay,
                  ["--drift" as string]: `${(seeded(i, 5) - 0.5) * 60}px`,
                }}
              />
            )
          case "stars":
            return (
              <span
                key={i}
                className="absolute block size-[2px] rounded-full bg-white"
                style={{ left, top: `${seeded(i, 6) * 55}%`, animation: `lofi-twinkle ${2 + seeded(i, 3) * 3}s ease-in-out infinite`, animationDelay: delay }}
              />
            )
          case "fireflies":
            return (
              <span
                key={i}
                className="absolute block size-[3px] rounded-full bg-amber-200 shadow-[0_0_6px_2px_rgba(253,230,138,0.6)]"
                style={{ left, bottom: `${seeded(i, 6) * 30}%`, animation: `lofi-float ${5 + seeded(i, 3) * 5}s ease-in-out infinite`, animationDelay: delay, ["--drift" as string]: `${(seeded(i, 5) - 0.5) * 80}px` }}
              />
            )
          case "dust":
            return (
              <span
                key={i}
                className="absolute block size-[2px] rounded-full bg-white/50"
                style={{ left, bottom: `${seeded(i, 6) * 60}%`, animation: `lofi-float ${8 + seeded(i, 3) * 8}s linear infinite`, animationDelay: delay, ["--drift" as string]: `${(seeded(i, 5) - 0.5) * 40}px` }}
              />
            )
        }
      })}
    </div>
  )
}

function VisualizerLayer({ type, color }: { type: Visualizer; color: string }) {
  if (type === "bars") {
    return (
      <div className="absolute inset-x-[30%] bottom-[5%] flex h-[10%] items-end justify-center gap-[0.5cqw]">
        {Array.from({ length: 28 }, (_, i) => (
          <span
            key={i}
            className="block h-full flex-1 origin-bottom rounded-t-sm"
            style={{ background: color, opacity: 0.85, animation: `lofi-bar ${0.5 + seeded(i, 8) * 0.9}s ease-in-out infinite`, animationDelay: `${-seeded(i, 9)}s` }}
          />
        ))}
      </div>
    )
  }
  return (
    <div className="absolute inset-x-0 bottom-[6%] h-[8%] overflow-hidden opacity-80">
      <svg viewBox="0 0 400 20" preserveAspectRatio="none" className="h-full w-[200%]" style={{ animation: "lofi-wave 6s linear infinite" }}>
        <path
          d={`M0 10 ${Array.from({ length: 81 }, (_, i) => `L${i * 5} ${10 + Math.sin(i * 0.7) * (3 + seeded(i % 40, 4) * 5)}`).join(" ")}`}
          fill="none"
          stroke={color}
          strokeWidth="1.5"
        />
      </svg>
    </div>
  )
}

export function PlayToggle({ paused, onToggle }: { paused: boolean; onToggle: () => void }) {
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-label={paused ? "Play preview" : "Pause preview"}
      className="absolute right-3 bottom-3 flex size-9 items-center justify-center rounded-full bg-black/40 text-white backdrop-blur hover:bg-black/60"
    >
      {paused ? <Play className="size-4 fill-current" /> : <Pause className="size-4" />}
    </button>
  )
}
