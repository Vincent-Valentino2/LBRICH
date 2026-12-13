import { useCallback, useState } from "react"
import { ExternalLink, Loader2, LogIn } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { api, useApi, type FlowStatus } from "@/lib/api"
import { cn } from "@/lib/utils"

/** Google Flow connection: a status dot, sign in, done signing in, check. Flow draws every picture (and Veo clips). */
export function FlowConnect({ className, why, onChange }: { className?: string; why?: string; onChange?: (s: FlowStatus) => void }) {
  const flow = useApi(() => api.flowStatus(), [])
  const [busy, setBusy] = useState(false)
  const s = flow.data

  const act = async (fn: () => Promise<FlowStatus | { message: string }>, ok?: (r: FlowStatus) => void) => {
    setBusy(true)
    try {
      const r = await fn()
      flow.refresh()
      if ("signed_in" in r) { onChange?.(r); ok?.(r) } else toast(r.message, { duration: 10000 })
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={cn("flex flex-wrap items-center gap-2 rounded-xl border bg-muted/40 p-3 text-sm", className)}>
      <span className={cn("size-2 rounded-full", s?.signed_in ? "bg-emerald-500" : s?.browser_open || s?.signin_window_open ? "bg-amber-500" : "bg-muted-foreground/40")} />
      <span className="min-w-0 flex-1">
        <span className="font-medium">Google Flow</span>{" "}
        <span className="text-muted-foreground">
          {flow.error ? "can't reach the app's backend" : !s ? "checking…" : s.busy ? "busy drawing a job (see Jobs)" : s.signed_in ? "connected"
            : s.signin_window_open ? "a sign-in window is open: sign in there, quit it (⌘Q), then press Done"
              : s.browser_open ? "not signed in" : "not connected yet"}
        </span>
        {why && !s?.signed_in && <span className="block text-xs text-muted-foreground">{why}</span>}
      </span>
      {busy && <Loader2 className="size-4 animate-spin text-muted-foreground" />}
      {s && !s.signed_in && s.signin_window_open && (
        <Button size="sm" disabled={busy} onClick={() => act(api.flowSigninFinish, (r) =>
          toast[r.signed_in ? "success" : "error"](r.signed_in ? "Flow is connected" : "Still not signed in. Try signing in again"))}>
          <LogIn /> Done signing in
        </Button>
      )}
      {s && !s.signed_in && !s.signin_window_open && (
        <Button size="sm" disabled={busy} onClick={() => act(() => api.flowSignin())}><LogIn /> Sign in to Flow</Button>
      )}
      <Button size="sm" variant="outline" disabled={busy} onClick={() => act(api.flowOpen, (r) =>
        r.signed_in ? toast.success("Flow is connected") : toast("Flow isn't signed in yet. Press “Sign in to Flow” first"))}>
        <ExternalLink /> {s?.signed_in ? "Show Flow" : "Check connection"}
      </Button>
    </div>
  )
}

/**
 * Before a step that needs Flow: checks the saved sign-in (opening Flow if needed) and, when it isn't signed in,
 * shows a dialog that walks through signing in instead of starting a job that would fail.
 */
export function useFlowGate() {
  const [ask, setAsk] = useState<{ what: string; resolve: (ok: boolean) => void } | null>(null)

  const ensure = useCallback(async (what: string) => {
    try {
      const s = await api.flowOpen()
      if (s.signed_in) return true
    } catch {
      // fall through to the dialog: it explains what to do
    }
    return new Promise<boolean>((resolve) => setAsk({ what, resolve }))
  }, [])

  const close = (ok: boolean) => { ask?.resolve(ok); setAsk(null) }

  const dialog = (
    <Dialog open={!!ask} onOpenChange={(o) => !o && close(false)}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Connect your Google Flow account first</DialogTitle>
          <DialogDescription>
            {ask?.what} uses Google Flow in a Chrome window this app controls. Sign in once with your Google account; the app keeps the session.
          </DialogDescription>
        </DialogHeader>
        <ol className="list-inside list-decimal space-y-1 text-sm text-muted-foreground">
          <li>Press <b className="text-foreground">Sign in to Flow</b>. A normal Chrome window opens.</li>
          <li>Sign in to Google there and open Flow once.</li>
          <li>Quit that window (⌘Q), then press <b className="text-foreground">Done signing in</b>.</li>
        </ol>
        <FlowConnect onChange={(s) => s.signed_in && close(true)} />
        <DialogFooter>
          <Button variant="outline" onClick={() => close(false)}>Not now</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
  return { ensure, dialog }
}
