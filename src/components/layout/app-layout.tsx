import { useEffect } from "react"
import { Outlet, ScrollRestoration, useSearchParams } from "react-router-dom"
import { toast } from "sonner"
import { SidebarInset, SidebarProvider, SidebarTrigger } from "@/components/ui/sidebar"
import { Separator } from "@/components/ui/separator"
import { AppSidebar } from "@/components/layout/app-sidebar"
import { ThemeToggle } from "@/components/layout/theme-toggle"

export function AppLayout() {
  return (
    <SidebarProvider defaultOpen={false}>
      <AppSidebar />
      <SidebarInset className="md:peer-data-[variant=inset]:rounded-[1.75rem] md:peer-data-[variant=inset]:border md:peer-data-[variant=inset]:overflow-clip">
        <header className="sticky top-0 z-10 flex h-14 items-center gap-2 border-b bg-background/80 px-4 backdrop-blur">
          <SidebarTrigger />
          <Separator orientation="vertical" className="h-5" />
          <div className="flex-1" />
          <ThemeToggle />
        </header>
        <main className="flex-1 p-4 md:p-6">
          <SignInResult />
          <Outlet />
          {/* Back restores where the page was scrolled to. */}
          <ScrollRestoration />
        </main>
      </SidebarInset>
    </SidebarProvider>
  )
}

/**
 * After a YouTube / TikTok / Facebook sign-in, the backend sends you back to the page you started on
 * with ?youtube=… or ?social=…. Show the result on any page, then tidy the URL.
 */
function SignInResult() {
  const [params, setParams] = useSearchParams()
  const yt = params.get("youtube")
  const so = params.get("social")
  useEffect(() => {
    if (!yt && !so) return
    const label = yt ? "YouTube" : (params.get("label") ?? "the platform")
    if ((yt ?? so) === "connected") toast.success(`Signed in to ${label}`)
    else toast.error(`${label} sign-in failed: ${params.get("reason") ?? "unknown error"}`, { duration: 12000 })
    const next = new URLSearchParams(params)
    for (const k of ["youtube", "social", "label", "reason"]) next.delete(k)
    setParams(next, { replace: true })
  }, [yt, so]) // eslint-disable-line react-hooks/exhaustive-deps
  return null
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string
  description?: string
  actions?: React.ReactNode
}) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}
