/**
 * Shared "back" and "which section am I in" logic, so every page goes back the same way.
 *
 * Back steps back through the app's own history (same URL, so the same tab, filter and month), and
 * only falls back to a parent list when there is nothing to go back to (a direct link or a new tab).
 *
 * The sidebar highlight follows where a detail page was opened from: a video opened from Planner keeps
 * Planner lit, a project opened from Projects keeps Projects lit.
 */
import { useRef } from "react"
import { useLocation, useNavigate, useNavigationType, type Location } from "react-router-dom"

/** True when the browser has an earlier entry inside this app to go back to. */
export function canGoBack(): boolean {
  const idx = (window.history.state as { idx?: number } | null)?.idx
  return typeof idx === "number" && idx > 0
}

/** Go back to the page the user came from, or to `fallback` when there is none. */
export function useBack(fallback: string) {
  const navigate = useNavigate()
  return () => (canGoBack() ? navigate(-1) : navigate(fallback, { replace: true }))
}

/** Sidebar sections and the paths that belong to each. Order matters only for readability. */
export const SECTIONS: { to: string; also?: string[] }[] = [
  { to: "/create", also: ["/formats"] },
  { to: "/videos", also: ["/explainers", "/cinematic"] },
  { to: "/content" },
  { to: "/planner" },
  { to: "/channels", also: ["/analytics", "/brands"] },
  { to: "/styles" },
  { to: "/jobs" },
  { to: "/settings" },
]

const ROOTS = new Set(SECTIONS.flatMap((s) => [s.to, ...(s.also ?? [])]))

/** The section a path belongs to by its URL alone. */
export function sectionOfPath(pathname: string): string {
  if (pathname === "/") return "/"
  const s = SECTIONS.find((x) => [x.to, ...(x.also ?? [])].some((p) => pathname === p || pathname.startsWith(p + "/")))
  return s?.to ?? "/"
}

/** A detail page: one item opened from a list (a project, a video, a brand), not a list itself. */
function isDetail(loc: Location): boolean {
  return !ROOTS.has(loc.pathname) || new URLSearchParams(loc.search).has("open")
}

const KEY = "lbrich.origin-section"
function readOrigins(): Record<string, string> {
  try { return JSON.parse(sessionStorage.getItem(KEY) ?? "{}") } catch { return {} }
}
function writeOrigin(locKey: string, section: string) {
  try {
    const all = readOrigins()
    all[locKey] = section
    const keys = Object.keys(all)
    for (const k of keys.slice(0, Math.max(0, keys.length - 200))) delete all[k] // keep it small
    sessionStorage.setItem(KEY, JSON.stringify(all))
  } catch { /* private window: highlight falls back to the URL */ }
}

/**
 * The sidebar section to highlight. A detail page opened from another section inherits that section;
 * the choice is remembered per history entry, so going back and forward keeps it.
 */
export function useActiveSection(): string {
  const loc = useLocation()
  const navType = useNavigationType()
  const prev = useRef<{ loc: Location; section: string } | null>(null)

  // A freshly loaded page has the shared key "default": nothing is remembered for it.
  const remember = loc.key !== "default"
  let section = remember ? readOrigins()[loc.key] : undefined
  if (!section) {
    const own = sectionOfPath(loc.pathname)
    const from = prev.current
    // Opened (or replaced in place) from somewhere else, and it's a detail page: keep where we came from.
    if (from && navType !== "POP" && isDetail(loc) && from.loc.key !== loc.key) {
      section = from.section
    } else {
      section = own
    }
    if (remember && from && from.loc.key !== loc.key) writeOrigin(loc.key, section)
  }
  if (prev.current?.loc.key !== loc.key) prev.current = { loc, section }
  return section
}
