import { createBrowserRouter, type RouteObject } from 'react-router'

import { AppShell } from '@/components/AppShell'
import { GuestOnly, RequireAuth } from '@/components/RequireAuth'
import { HomeRoute } from '@/pages/HomeRoute'
import { NotFoundPage, RouteErrorPage } from '@/pages/ErrorPage'

// Pages loaded on demand: the first load only downloads what the visitor sees.
const lazyPage = (load: () => Promise<{ default: React.ComponentType }>) => async () => ({
  Component: (await load()).default,
})

export const routes: RouteObject[] = [
  {
    Component: AppShell,
    ErrorBoundary: RouteErrorPage,
    children: [
      { index: true, Component: HomeRoute },
      {
        Component: GuestOnly,
        children: [
          { path: 'login', lazy: lazyPage(() => import('@/pages/LoginPage')) },
          { path: 'register', lazy: lazyPage(() => import('@/pages/RegisterPage')) },
        ],
      },
      {
        Component: RequireAuth,
        children: [
          { path: 'jobs/:jobId', lazy: lazyPage(() => import('@/pages/JobPage')) },
          { path: 'reports/:reportId', lazy: lazyPage(() => import('@/pages/ReportPage')) },
          { path: 'history', lazy: lazyPage(() => import('@/pages/HistoryPage')) },
          { path: 'projects/:projectId', lazy: lazyPage(() => import('@/pages/ProjectPage')) },
          { path: 'analytics', lazy: lazyPage(() => import('@/pages/AnalyticsPage')) },
          { path: 'settings', lazy: lazyPage(() => import('@/pages/SettingsPage')) },
        ],
      },
      { path: '*', Component: NotFoundPage },
    ],
  },
]

export const createRouter = () => createBrowserRouter(routes)
