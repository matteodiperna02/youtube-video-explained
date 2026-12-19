import { ChartColumn, ChevronsLeft, Folder, FolderPlus, History, Plus } from 'lucide-react'
import { type ReactNode, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { NavLink, useLocation, useNavigate } from 'react-router'
import { toast } from 'sonner'

import type { HistoryItem } from '@/api/client'
import { RECENT_LIMIT, useCreateProject, useHistory, useProjects } from '@/api/queries'
import { InlineRename, NameDialog, VideoActions } from '@/components/VideoActions'
import { Separator } from '@/components/ui/separator'
import { Skeleton } from '@/components/ui/skeleton'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { useRenameVideo } from '@/hooks/use-rename-video'
import { PROJECT_NAME_MAX, TITLE_MAX } from '@/lib/limits'
import { cn } from '@/lib/utils'

const SECTION_TITLE = 'px-3 text-xs font-medium tracking-wide text-muted-foreground uppercase'
const ITEM =
  'rounded-md px-3 py-1.5 text-sm text-sidebar-foreground/85 transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground'
const ITEM_ACTIVE = 'bg-sidebar-accent font-medium text-sidebar-accent-foreground'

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

/** One recent video: its link and, on hover (always on touch screens, and while one of
 * them has the focus), the pencil, folder and trash icons (TODO item 7). */
function RecentItem({ item, onNavigate }: { item: HistoryItem; onNavigate?: () => void }) {
  const { t } = useTranslation()
  const { pathname } = useLocation()
  const rename = useRenameVideo()
  const [editing, setEditing] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const href = `/reports/${item.report_id}`
  const title = item.title || item.youtube_id
  const current = pathname === href

  if (editing) {
    return (
      <li>
        <InlineRename
          value={title}
          label={t('Video name')}
          maxLength={TITLE_MAX}
          onSave={(name) => rename(item.report_id, name)}
          onDone={() => setEditing(false)}
          className="h-8 bg-background"
        />
      </li>
    )
  }
  // The icons cover the end of the title: the title makes room for them when shown.
  const room = 'pr-[5.25rem]'
  return (
    <li className="group/item relative">
      <NavLink
        to={href}
        onClick={onNavigate}
        title={title}
        aria-current={current ? 'page' : undefined}
        className={cn(
          ITEM,
          'block truncate group-focus-within/item:bg-sidebar-accent group-focus-within/item:pr-[5.25rem] group-hover/item:bg-sidebar-accent group-hover/item:pr-[5.25rem] group-hover/item:text-sidebar-accent-foreground [@media(hover:none)]:pr-[5.25rem]',
          current && ITEM_ACTIVE,
          menuOpen && cn('bg-sidebar-accent', room),
        )}
      >
        {title}
      </NavLink>
      <VideoActions
        item={item}
        onRename={() => setEditing(true)}
        onMenuOpenChange={setMenuOpen}
        className={cn(
          'absolute inset-y-0 right-1 opacity-0 transition-opacity group-focus-within/item:opacity-100 group-hover/item:opacity-100 [@media(hover:none)]:opacity-100',
          menuOpen && 'opacity-100',
        )}
      />
    </li>
  )
}

function RecentList({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useTranslation()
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
      <h2 id="recent-nav-title" className={cn(SECTION_TITLE, 'pb-1.5')}>
        {t('Recent')}
      </h2>
      <ul className="space-y-0.5">
        {recent.data.map((item) => (
          <RecentItem key={item.report_id} item={item} onNavigate={onNavigate} />
        ))}
      </ul>
    </section>
  )
}

/** The user's projects: folders of videos (TODO item 7). */
function ProjectList({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useTranslation()
  const projects = useProjects()
  const create = useCreateProject()
  const navigate = useNavigate()
  const [creating, setCreating] = useState(false)
  const items = projects.data ?? []

  return (
    <section aria-labelledby="projects-nav-title">
      <div className="flex items-center justify-between pr-1 pb-1.5">
        <h2 id="projects-nav-title" className={SECTION_TITLE}>
          {t('Projects')}
        </h2>
        <Tooltip>
          <TooltipTrigger asChild>
            <button
              type="button"
              onClick={() => setCreating(true)}
              aria-label={t('New project')}
              className="flex size-6 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground [&_svg]:size-3.5"
            >
              <Plus />
            </button>
          </TooltipTrigger>
          <TooltipContent side="right">{t('New project')}</TooltipContent>
        </Tooltip>
      </div>
      {projects.isPending ? (
        <Skeleton className="mx-3 h-4" aria-hidden />
      ) : items.length ? (
        <ul className="space-y-0.5">
          {items.map((project) => (
            <li key={project.id}>
              <NavLink
                to={`/projects/${project.id}`}
                onClick={onNavigate}
                className={({ isActive }) =>
                  cn(ITEM, 'flex items-center gap-2', isActive && ITEM_ACTIVE)
                }
              >
                <Folder className="size-4 shrink-0 text-brand" aria-hidden />
                <span className="flex-1 truncate">{project.name}</span>
                <span
                  className="text-xs text-muted-foreground tabular-nums"
                  aria-label={t('{{n}} videos', { n: project.report_count })}
                >
                  {project.report_count}
                </span>
              </NavLink>
            </li>
          ))}
        </ul>
      ) : (
        <button
          type="button"
          onClick={() => setCreating(true)}
          className={cn(ITEM, 'flex w-full items-center gap-2 text-muted-foreground')}
        >
          <FolderPlus className="size-4 shrink-0" aria-hidden />
          <span className="truncate">{t('Group your videos in a project')}</span>
        </button>
      )}
      <NameDialog
        open={creating}
        onOpenChange={setCreating}
        title={t('New project')}
        description={t('Then add videos with the folder icon next to them.')}
        label={t('Project name')}
        maxLength={PROJECT_NAME_MAX}
        submitLabel={t('Create')}
        onSubmit={async (name) => {
          const project = await create.mutateAsync(name)
          toast.success(t('Project “{{name}}” created.', { name: project.name }))
          onNavigate?.()
          navigate(`/projects/${project.id}`)
        }}
      />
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
          <li>
            <SideLink
              to="/analytics"
              icon={<ChartColumn />}
              label={t('Analytics')}
              collapsed={collapsed}
              onNavigate={onNavigate}
            />
          </li>
        </ul>
      </nav>
      {collapsed ? (
        <div className="flex-1" />
      ) : (
        <div className="-mx-3 min-h-0 flex-1 space-y-4 overflow-y-auto px-3">
          {/* Lines between the menu, the projects and the recent videos (TODO item 6). */}
          <Separator className="bg-sidebar-border" />
          <ProjectList onNavigate={onNavigate} />
          <Separator className="bg-sidebar-border" />
          <RecentList onNavigate={onNavigate} />
        </div>
      )}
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
