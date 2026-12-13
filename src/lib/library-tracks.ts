import type { LibraryTrack } from "@/lib/api"
import { moodById } from "@/lib/lofi"
import { uid } from "@/lib/generator"
import type { MixTrack } from "@/types"

/** Turn a library song into a tracklist entry (real length, real audio). */
export function toMixTrack(t: LibraryTrack): MixTrack {
  const mood = moodById(t.mood_id)
  return {
    id: uid(),
    title: t.title,
    durationSec: Math.round(t.duration_sec),
    bpm: Math.round((mood.bpm[0] + mood.bpm[1]) / 2),
    source: "library",
    libraryTrackId: t.id,
    audioUrl: t.url,
  }
}
