import { createContext, useContext, useEffect, useReducer, type ReactNode } from "react"
import type { VideoProject } from "@/types"

interface State {
  videos: VideoProject[]
}

type Action =
  | { type: "video/upsert"; video: VideoProject }
  | { type: "video/patch"; id: string; patch: Partial<VideoProject> }
  | { type: "video/delete"; id: string }

const STORAGE_KEY = "lbrich:v1"
/** Ids of the old demo videos; dropped from storage saved before they were removed. */
const OLD_DEMO_IDS = new Set(["v1", "v2", "v3", "v4", "v5", "lofi1"])

function load(): State {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (raw) {
      const saved = JSON.parse(raw) as { videos?: VideoProject[] }
      return { videos: (saved.videos ?? []).filter((v) => !OLD_DEMO_IDS.has(v.id)) }
    }
  } catch {
    /* ignore corrupt storage */
  }
  return { videos: [] }
}

const now = () => new Date().toISOString()

function reducer(state: State, action: Action): State {
  switch (action.type) {
    case "video/upsert": {
      const exists = state.videos.some((v) => v.id === action.video.id)
      return {
        ...state,
        videos: exists
          ? state.videos.map((v) => (v.id === action.video.id ? action.video : v))
          : [action.video, ...state.videos],
      }
    }
    case "video/patch":
      return {
        ...state,
        videos: state.videos.map((v) =>
          v.id === action.id ? { ...v, ...action.patch, updatedAt: now() } : v,
        ),
      }
    case "video/delete":
      return {
        ...state,
        videos: state.videos.filter((v) => v.id !== action.id),
      }
  }
}

const StoreContext = createContext<{ state: State; dispatch: React.Dispatch<Action> } | null>(null)

export function StoreProvider({ children }: { children: ReactNode }) {
  const [state, dispatch] = useReducer(reducer, undefined, load)

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state))
  }, [state])

  return <StoreContext.Provider value={{ state, dispatch }}>{children}</StoreContext.Provider>
}

export function useStore() {
  const ctx = useContext(StoreContext)
  if (!ctx) throw new Error("useStore must be used inside <StoreProvider>")
  return ctx
}
