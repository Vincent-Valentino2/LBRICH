import { createBrowserRouter, Navigate, RouterProvider } from "react-router-dom"
import { AppLayout } from "@/components/layout/app-layout"
import { DashboardPage } from "@/pages/dashboard"
import { VideosPage } from "@/pages/videos"
import { CreatePage } from "@/pages/create"
import { CreateLofiPage } from "@/pages/create-lofi"
import { PlannerPage } from "@/pages/planner"
import { SettingsPage } from "@/pages/settings"
import { JobsPage } from "@/pages/jobs"
import { StylesPage } from "@/pages/styles"
import { ContentPage } from "@/pages/content"
import { ChannelsPage } from "@/pages/channels"
import { ExplainersPage } from "@/pages/explainers"
import { ExplainerPage } from "@/pages/explainer"
import { StyleLabPage } from "@/pages/style-lab"
import { CinematicListPage } from "@/pages/cinematic"
import { CinematicStoryPage } from "@/pages/cinematic-story"
import { CinematicNewPage } from "@/pages/cinematic-new"
import { ChannelManagePage } from "@/pages/channel-manage"
import { BrandPage } from "@/pages/brand"
import { AnalyticsPage } from "@/pages/analytics"
import { ChannelAnalyticsPage } from "@/pages/analytics-channel"
import { VideoAnalyticsPage } from "@/pages/analytics-video"

const router = createBrowserRouter([
  {
    element: <AppLayout />,
    children: [
      { index: true, element: <DashboardPage /> },
      { path: "videos", element: <VideosPage /> },
      { path: "videos/:id", element: <Navigate to="/videos" replace /> },
      { path: "create", element: <CreatePage /> },
      { path: "create/lofi", element: <CreateLofiPage /> },
      { path: "content", element: <ContentPage /> },
      { path: "channels", element: <ChannelsPage /> },
      { path: "explainers", element: <ExplainersPage /> },
      { path: "explainers/style-lab", element: <StyleLabPage /> },
      { path: "explainers/:id", element: <ExplainerPage /> },
      { path: "cinematic", element: <CinematicListPage /> },
      { path: "cinematic/new", element: <CinematicNewPage /> },
      { path: "cinematic/:id", element: <CinematicStoryPage /> },
      { path: "channels/:id/manage", element: <ChannelManagePage /> },
      { path: "brands/:id", element: <BrandPage /> },
      { path: "analytics", element: <AnalyticsPage /> },
      { path: "analytics/channels/:id", element: <ChannelAnalyticsPage /> },
      { path: "analytics/videos/:id", element: <VideoAnalyticsPage /> },
      { path: "planner", element: <PlannerPage /> },
      { path: "formats", element: <Navigate to="/create" replace /> }, // merged into New video
      { path: "niches", element: <Navigate to="/create" replace /> },
      { path: "styles", element: <StylesPage /> },
      { path: "settings", element: <SettingsPage /> },
      { path: "jobs", element: <JobsPage /> },
      { path: "*", element: <DashboardPage /> },
    ],
  },
])

export default function App() {
  return <RouterProvider router={router} />
}
