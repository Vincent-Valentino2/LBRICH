import { useTheme } from "next-themes"
import { Link } from "react-router-dom"
import { FlowConnect } from "@/components/accounts/flow-connect"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { PageHeader } from "@/components/layout/app-layout"
import { ClaudeSetup, useClaudeStatus } from "@/components/scripts/claude-writer"

export function SettingsPage() {
  const { theme, setTheme } = useTheme()
  const claude = useClaudeStatus()
  return (
    <>
      <PageHeader title="Settings" description="Accounts the app uses and how it looks." />
      <div className="grid max-w-2xl gap-4">
        <Card>
          <CardHeader>
            <CardTitle>Accounts</CardTitle>
            <CardDescription>What the app signs in to on your behalf. Each step that needs one asks you when it isn't connected.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <FlowConnect why="Needed to draw pictures (character sheets, keyframes, thumbnails) and for Veo clips." />
            <div className="flex flex-wrap items-center gap-2 rounded-xl border bg-muted/40 p-3 text-sm">
              <span className="size-2 rounded-full bg-emerald-500" />
              <span className="flex-1"><span className="font-medium">Narrator voices</span> <span className="text-muted-foreground">free Microsoft voices, no account needed</span></span>
            </div>
            <div className="flex flex-wrap items-center gap-2 rounded-xl border bg-muted/40 p-3 text-sm">
              <span className="size-2 rounded-full bg-muted-foreground/40" />
              <span className="flex-1"><span className="font-medium">YouTube and other platforms</span> <span className="text-muted-foreground">connected per brand, for posting</span></span>
              <Link to="/channels" className="text-sm font-medium text-primary hover:underline">Brands</Link>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Claude</CardTitle>
            <CardDescription>Writes explainer and cinematic scripts (after asking you a few questions), using the Claude Code CLI on this Mac and your own Claude plan. It can only write text: no files, no commands.</CardDescription>
          </CardHeader>
          <CardContent>
            <ClaudeSetup status={claude.data} onRecheck={claude.recheck} showModel />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Appearance</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            <Label>Theme</Label>
            <Select value={theme} onValueChange={setTheme}>
              <SelectTrigger className="w-48"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="system">System</SelectItem>
                <SelectItem value="light">Light</SelectItem>
                <SelectItem value="dark">Dark</SelectItem>
              </SelectContent>
            </Select>
          </CardContent>
        </Card>
      </div>
    </>
  )
}
