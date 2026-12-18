import { ChevronsLeft, History, Plus } from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { NavLink, useLocation } from 'react-router'

import { RECENT_LIMIT, useHistory } from '@/api/queries'
import { Skeleton } from '@/components/ui/skeleton'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'

function SideLink({
  to,
  icon,
  label,
  collapsed,
  onNavigate,
}: {
  to: string
  icon: ReactNode
  label: string
  collapsed: boolean
  onNavigate?: () => void
}) {
  const link = (
    <NavLink
      to={to}
      end
      onClick={onNavigate}
      aria-label={collapsed ? label : undefined}
      className={({ isActive }) =>
        cn(
          'flex h-10 items-center gap-3 rounded-lg px-3 text-sm font-medium text-sidebar-foreground transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground [&_svg]:size-[1.125rem] [&_svg]:shrink-0',
          isActive && 'bg-sidebar-accent text-sidebar-accent-foreground',
          collapsed && 'justify-center px-0',
        )
      }
    >
      {icon}
      {!collapsed && <span className="truncate">{label}</span>}
    </NavLink>
  )
  if (!collapsed) return link
  return (
    <Tooltip>
      <TooltipTrigger asChild>{link}</TooltipTrigger>
      <TooltipContent side="right">{label}</TooltipContent>
    </Tooltip>
  )
}

function RecentList({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useTranslation()
  const { pathname } = useLocation()
  const recent = useHistory('', RECENT_LIMIT)

  if (recent.isPending) {
    return (
      <div className="space-y-2 px-3 pt-1" aria-hidden>
        {[0, 1, 2].map((i) => (
          <Skeleton key={i} className="h-4 w-full" />
        ))}
      </div>
    )
  }
  if (!recent.data?.length) return null
  return (
    <section aria-labelledby="recent-nav-title" className="min-h-0">
      <h2
        id="recent-nav-title"
        className="px-3 pb-1.5 text-xs font-medium tracking-wide text-muted-foreground uppercase"
      >
        {t('Recent')}
      </h2>
      <ul className="space-y-0.5">
        {recent.data.map((item) => {
          const href = `/reports/${item.report_id}`
          const title = item.title || item.youtube_id
          return (
            <li key={item.report_id}>
              <NavLink
                to={href}
                onClick={onNavigate}
                title={title}
                aria-current={pathname === href ? 'page' : undefined}
                className={cn(
                  'block truncate rounded-md px-3 py-1.5 text-sm text-sidebar-foreground/85 transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground',
                  pathname === href &&
                    'bg-sidebar-accent font-medium text-sidebar-accent-foreground',
                )}
              >
                {title}
              </NavLink>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

/** Content of the sidebar: the same in the desktop column and in the phone drawer. */
export function SidebarContent({
  collapsed = false,
  onToggle,
  onNavigate,
}: {
  collapsed?: boolean
  onToggle?: () => void
  onNavigate?: () => void
}) {
  const { t } = useTranslation()
  const toggleLabel = collapsed ? t('Expand the sidebar') : t('Collapse the sidebar')
  return (
    <div className="flex h-full flex-col gap-4 p-3">
      <nav aria-label={t('Main')}>
        <ul className="space-y-0.5">
          <li>
            <SideLink
              to="/"
              icon={<Plus />}
              label={t('New analysis')}
              collapsed={collapsed}
              onNavigate={onNavigate}
            />
          </li>
          <li>
            <SideLink
              to="/history"
              icon={<History />}
              label={t('History')}
              collapsed={collapsed}
              onNavigate={onNavigate}
            />
          </li>
        </ul>
      </nav>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {!collapsed && <RecentList onNavigate={onNavigate} />}
      </div>
      {onToggle && (
        <button
          type="button"
          onClick={onToggle}
          aria-expanded={!collapsed}
          aria-label={toggleLabel}
          title={toggleLabel}
          className={cn(
            'flex h-10 items-center gap-3 rounded-lg px-3 text-sm text-muted-foreground transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground',
            collapsed && 'justify-center px-0',
          )}
        >
          <ChevronsLeft
            className={cn('size-[1.125rem] transition-transform', collapsed && 'rotate-180')}
            aria-hidden
          />
          {!collapsed && <span>{t('Collapse')}</span>}
        </button>
      )}
    </div>
  )
}
