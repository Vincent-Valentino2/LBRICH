import { useSyncExternalStore } from "react"
import { toast } from "sonner"

/** One shared <audio> for all previews: starting a sample stops the previous one. */
type State = { key: string | null; loading: boolean }
let state: State = { key: null, loading: false }
const listeners = new Set<() => void>()
const set = (s: State) => {
  state = s
  listeners.forEach((l) => l())
}

let audio: HTMLAudioElement | null = null
function el() {
  if (!audio) {
    audio = new Audio()
    audio.addEventListener("playing", () => set({ ...state, loading: false }))
    audio.addEventListener("ended", () => set({ key: null, loading: false }))
    audio.addEventListener("error", () => {
      if (!state.key) return
      set({ key: null, loading: false })
      toast.error("Couldn't load the sample — is the LBRich backend running?")
    })
  }
  return audio
}

export function toggleSample(key: string, url: string) {
  const a = el()
  if (state.key === key) {
    a.pause()
    set({ key: null, loading: false })
    return
  }
  a.pause()
  a.src = url
  set({ key, loading: true })
  a.play().catch(() => {
    /* error event handles it */
  })
}

export function stopSample() {
  audio?.pause()
  set({ key: null, loading: false })
}

export function useSamplePlayer() {
  return useSyncExternalStore(
    (l) => (listeners.add(l), () => listeners.delete(l)),
    () => state,
  )
}
