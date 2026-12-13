import type { Scene } from "@/types"

export const uid = () => Math.random().toString(36).slice(2, 10)

export const totalDuration = (scenes: Scene[]) => scenes.reduce((s, x) => s + x.durationSec, 0)

export const formatDuration = (sec: number) =>
  `${Math.floor(sec / 60)}:${String(Math.round(sec % 60)).padStart(2, "0")}`
