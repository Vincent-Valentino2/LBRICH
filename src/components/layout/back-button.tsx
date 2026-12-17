import { ArrowLeft } from "lucide-react"
import { Button } from "@/components/ui/button"
import { useBack } from "@/lib/nav"
import { cn } from "@/lib/utils"

/**
 * The one back control every page uses: returns to the page the user came from (same tab, filter and
 * month); `fallback` is only used when there is nothing to go back to, e.g. after opening a direct link.
 */
export function BackButton({ fallback, label, className }: { fallback: string; label?: React.ReactNode; className?: string }) {
  const back = useBack(fallback)
  return (
    <Button variant="ghost" size={label ? "sm" : "icon"} aria-label="Back" className={cn(className)} onClick={back}>
      <ArrowLeft />{label}
    </Button>
  )
}
