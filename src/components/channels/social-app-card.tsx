import { useState } from "react"
import { CheckCircle2, Copy, ExternalLink, KeyRound } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { api, type SocialApps } from "@/lib/api"

const COPY = {
  tiktok: {
    title: "TikTok developer app",
    keyLabel: "Client key",
    secretLabel: "Client secret",
    steps: [
      <>Create an app at <a className="underline" href="https://developers.tiktok.com/apps" target="_blank" rel="noreferrer">developers.tiktok.com <ExternalLink className="inline size-3" /></a> and add the <b>Login Kit</b> and <b>Content Posting API</b> products (turn on Direct Post).</>,
      <>Under Login Kit, choose platform <b>Desktop</b> — TikTok only accepts an <code>http://localhost</code> redirect for Desktop apps — and add this redirect URI:</>,
      <>Add scopes <code>user.info.basic</code>, <code>user.info.stats</code>, <code>video.publish</code>, <code>video.upload</code>. While the app is in Sandbox, add your TikTok account as a target user.</>,
      <>Paste the app's Client key and Client secret below.</>,
    ],
    note: "Until TikTok audits your app, it can only post privately (“Only me”) or send videos to your TikTok drafts to finish in the app.",
  },
  meta: {
    title: "Meta developer app (Facebook + Instagram)",
    keyLabel: "App ID",
    secretLabel: "App secret",
    steps: [
      <>Create a <b>Business</b> app at <a className="underline" href="https://developers.facebook.com/apps" target="_blank" rel="noreferrer">developers.facebook.com <ExternalLink className="inline size-3" /></a> and add <b>Facebook Login for Business</b>.</>,
      <>In Facebook Login → Settings, add this Valid OAuth Redirect URI:</>,
      <>Your Instagram account must be a professional (Business/Creator) account linked to a Facebook Page. While the app is in development mode, only people with a role on the app can sign in.</>,
      <>Paste the App ID and App secret (App settings → Basic) below.</>,
    ],
    note: "One Meta app serves every Facebook Page and Instagram account you manage.",
  },
} as const

/** One-time developer-app setup for TikTok or Meta; shared by all brands. */
export function SocialAppCard({ provider, apps, onSaved }: { provider: "tiktok" | "meta"; apps: SocialApps | null; onSaved: () => void }) {
  const s = apps?.[provider]
  const c = COPY[provider]
  const [editing, setEditing] = useState(false)
  const [key, setKey] = useState("")
  const [secret, setSecret] = useState("")
  const [busy, setBusy] = useState(false)
  if (!s) return null

  if (s.configured && !editing) {
    return (
      <div className="flex items-center gap-2 rounded-xl border p-3 text-sm">
        <CheckCircle2 className="size-4 text-emerald-500" />
        <span className="font-medium">{c.title}</span>
        <span className="text-muted-foreground">set up{s.key ? ` (${s.key}…)` : ""}</span>
        <Button size="sm" variant="ghost" className="ml-auto" onClick={() => setEditing(true)}>Replace keys</Button>
      </div>
    )
  }

  return (
    <div className="space-y-3 rounded-xl border p-4 text-sm">
      <div className="flex items-center gap-2 font-medium"><KeyRound className="size-4" /> {c.title} — one-time setup</div>
      <ol className="list-decimal space-y-2 pl-5 marker:text-muted-foreground">
        {c.steps.map((step, i) => (
          <li key={i}>
            {step}
            {i === 1 && (
              <div className="mt-1.5 flex items-center gap-2">
                <code className="rounded-md bg-muted px-2 py-1 text-xs">{s.redirect_uri}</code>
                <Button variant="ghost" size="icon-sm" aria-label="Copy redirect URI" onClick={() => (navigator.clipboard?.writeText(s.redirect_uri), toast("Copied"))}>
                  <Copy />
                </Button>
              </div>
            )}
          </li>
        ))}
      </ol>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor={`${provider}-key`}>{c.keyLabel}</Label>
          <Input id={`${provider}-key`} value={key} onChange={(e) => setKey(e.target.value)} autoComplete="off" />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor={`${provider}-secret`}>{c.secretLabel}</Label>
          <Input id={`${provider}-secret`} type="password" value={secret} onChange={(e) => setSecret(e.target.value)} autoComplete="off" />
        </div>
      </div>
      <div className="flex gap-2">
        <Button
          size="sm"
          disabled={busy || !key.trim() || !secret.trim()}
          onClick={async () => {
            setBusy(true)
            try {
              await api.saveSocialApp(provider, key, secret)
              setKey("")
              setSecret("")
              setEditing(false)
              onSaved()
              toast.success("Saved — now sign in")
            } catch (e) {
              toast.error((e as Error).message)
            } finally {
              setBusy(false)
            }
          }}
        >
          Save keys
        </Button>
        {editing && <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>Cancel</Button>}
      </div>
      <p className="rounded-lg bg-muted p-3 text-xs text-muted-foreground">{c.note} Keys stay in <code>backend/secrets/</code>.</p>
    </div>
  )
}
