import { useRef, useState } from "react"
import { CheckCircle2, ChevronDown, Copy, ExternalLink, FileUp } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { api, useApi } from "@/lib/api"
import { cn } from "@/lib/utils"

/** One-time Google Cloud OAuth app setup — shared by every YouTube channel. */
export function YouTubeAppCard() {
  const app = useApi(() => api.youtubeApp(), [])
  const fileRef = useRef<HTMLInputElement>(null)
  const [open, setOpen] = useState(false)
  const s = app.data
  if (!s) return null
  const expanded = !s.configured || open

  return (
    <div className="rounded-[var(--radius)] border bg-card p-4 text-sm">
      <button type="button" className="flex w-full items-center gap-2 text-left" onClick={() => setOpen((o) => !o)}>
        {s.configured ? <CheckCircle2 className="size-4 text-emerald-500" /> : <span className="size-2 rounded-full bg-amber-500" />}
        <span className="font-medium">YouTube API app</span>
        <span className="text-muted-foreground">
          {s.configured ? "set up — connect as many YouTube channels as you like" : "one-time setup needed before connecting YouTube channels"}
        </span>
        <ChevronDown className={cn("ml-auto size-4 transition-transform", expanded && "rotate-180")} />
      </button>
      {expanded && (
        <div className="mt-3 space-y-3">
          <ol className="list-decimal space-y-2.5 pl-5 marker:text-muted-foreground">
            <li>
              In <a className="underline" href="https://console.cloud.google.com/projectcreate" target="_blank" rel="noreferrer">Google Cloud <ExternalLink className="inline size-3" /></a>,
              create a project and{" "}
              <a className="underline" href="https://console.cloud.google.com/apis/library/youtube.googleapis.com" target="_blank" rel="noreferrer">
                enable the YouTube Data API v3 <ExternalLink className="inline size-3" />
              </a>.
            </li>
            <li>
              Set up the <a className="underline" href="https://console.cloud.google.com/auth/overview" target="_blank" rel="noreferrer">OAuth consent screen <ExternalLink className="inline size-3" /></a>{" "}
              (External, testing) and add the Google accounts that own your channels as test users.
            </li>
            <li>
              Create an <a className="underline" href="https://console.cloud.google.com/auth/clients" target="_blank" rel="noreferrer">OAuth client <ExternalLink className="inline size-3" /></a>{" "}
              of type <b>Web application</b> with this Authorized redirect URI:
              <div className="mt-1.5 flex items-center gap-2">
                <code className="rounded-md bg-muted px-2 py-1 text-xs">{s.redirect_uri}</code>
                <Button variant="ghost" size="icon-sm" aria-label="Copy redirect URI" onClick={() => (navigator.clipboard?.writeText(s.redirect_uri), toast("Copied"))}>
                  <Copy />
                </Button>
              </div>
            </li>
            <li>
              Download the client JSON:{" "}
              <Button size="sm" variant={s.configured ? "outline" : "default"} onClick={() => fileRef.current?.click()}>
                <FileUp /> {s.configured ? "Replace client JSON" : "Add client JSON"}
              </Button>
              <input
                ref={fileRef}
                type="file"
                accept="application/json,.json"
                hidden
                onChange={async (e) => {
                  const f = e.target.files?.[0]
                  e.target.value = ""
                  if (!f) return
                  try {
                    await api.youtubeClientSecret(f)
                    toast.success("Client JSON saved — now connect your channels below")
                    app.refresh()
                  } catch (err) {
                    toast.error((err as Error).message, { duration: 12000 })
                  }
                }}
              />
            </li>
          </ol>
          <p className="rounded-lg bg-muted p-3 text-xs text-muted-foreground">
            <b className="text-foreground">Heads-up from YouTube:</b> uploads from a new, unaudited API project are <b>private</b> until the
            project passes YouTube's API compliance audit. Quota is ~6 uploads/day per project (1,600 of 10,000 units each), shared by all
            channels. Credentials stay in <code>backend/secrets/</code>.
          </p>
        </div>
      )}
    </div>
  )
}
