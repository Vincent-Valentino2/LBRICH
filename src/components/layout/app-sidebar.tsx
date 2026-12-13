import { NavLink, useLocation } from "react-router-dom"
import {
  CalendarDays,
  Clapperboard,
  RadioTower,
  LayoutDashboard,
  Layers,
  LibraryBig,
  ListChecks,
  Palette,
  Settings,
  Sparkles,
  WandSparkles,
} from "lucide-react"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
} from "@/components/ui/sidebar"
import { Button } from "@/components/ui/button"

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/videos", label: "Projects", icon: Clapperboard, also: ["/explainers", "/cinematic"] },
  { to: "/content", label: "Finished videos", icon: LibraryBig },
  { to: "/planner", label: "Planner", icon: CalendarDays },
  { to: "/channels", label: "Brands", icon: RadioTower, also: ["/analytics", "/brands"] },
] as { to: string; label: string; icon: typeof Layers; also?: string[] }[]

/** Setup: how pictures look. */
const SETUP = [
  { to: "/styles", label: "Image styles", icon: Palette },
  { to: "/jobs", label: "Jobs", icon: ListChecks },
] as { to: string; label: string; icon: typeof Layers; also?: string[] }[]

export function AppSidebar() {
  const { pathname } = useLocation()

  const isActive = (to: string, also: string[] = []) =>
    to === "/" ? pathname === "/" : [to, ...also].some((p) => pathname.startsWith(p))

  const navItem = (item: (typeof NAV)[number]) => (
    <SidebarMenuItem key={item.to}>
      <SidebarMenuButton asChild tooltip={item.label} isActive={isActive(item.to, item.also)}>
        <NavLink to={item.to}>
          <item.icon />
          <span>{item.label}</span>
        </NavLink>
      </SidebarMenuButton>
    </SidebarMenuItem>
  )

  return (
    <Sidebar collapsible="icon" variant="inset">
      <SidebarHeader>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton size="lg" asChild>
              <NavLink to="/">
                <div className="flex aspect-square size-8 items-center justify-center rounded-lg bg-gradient-to-br from-[#6c4df7] to-[#ff1476] text-white">
                  <Sparkles className="size-4" />
                </div>
                <div className="grid flex-1 text-left leading-tight">
                  <span className="font-semibold">LBRich</span>
                  <span className="text-xs text-muted-foreground">Faceless video studio</span>
                </div>
              </NavLink>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupContent>
            <Button asChild className="w-full group-data-[collapsible=icon]:hidden">
              <NavLink to="/create">
                <WandSparkles /> New video
              </NavLink>
            </Button>
          </SidebarGroupContent>
        </SidebarGroup>
        <SidebarGroup>
          <SidebarGroupLabel>Studio</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              <SidebarMenuItem className="mb-3 hidden group-data-[collapsible=icon]:block">
                <SidebarMenuButton
                  asChild
                  tooltip="New video"
                  isActive={isActive("/create", ["/formats"])}
                  className="border-2 border-dashed border-primary text-primary hover:text-primary"
                >
                  <NavLink to="/create">
                    <WandSparkles />
                    <span>New video</span>
                  </NavLink>
                </SidebarMenuButton>
              </SidebarMenuItem>
              {NAV.map(navItem)}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
        <SidebarGroup>
          <SidebarGroupLabel>Setup</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>{SETUP.map(navItem)}</SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>
      <SidebarFooter>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton asChild tooltip="Settings" isActive={isActive("/settings")}>
              <NavLink to="/settings">
                <Settings />
                <span>Settings</span>
              </NavLink>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  )
}
