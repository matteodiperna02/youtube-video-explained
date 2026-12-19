import { Folder, FolderOpen, Pencil, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'

import { ApiError, type HistoryItem } from '@/api/client'
import { useDeleteProject, useHistory, useProjects, useRenameProject } from '@/api/queries'
import { VideoCard } from '@/components/VideoCard'
import { InlineRename, NameDialog, VideoActions } from '@/components/VideoActions'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useDocumentTitle } from '@/hooks/use-document-title'
import { useRenameVideo } from '@/hooks/use-rename-video'
import { PROJECT_NAME_MAX, TITLE_MAX } from '@/lib/limits'
import { MessagePage } from '@/pages/ErrorPage'

/** A video of the project, with the same actions as in the sidebar. */
function ProjectVideo({ item }: { item: HistoryItem }) {
  const { t } = useTranslation()
  const rename = useRenameVideo()
  const [renaming, setRenaming] = useState(false)
  return (
    <li className="group/item flex items-center gap-2">
      <div className="min-w-0 flex-1">
        <VideoCard item={item} />
      </div>
      <VideoActions
        item={item}
        onRename={() => setRenaming(true)}
        className="flex-col gap-1 sm:flex-row"
      />
      <NameDialog
        open={renaming}
        onOpenChange={setRenaming}
        title={t('Rename the video')}
        description={t('Only for you: the report keeps the title of the video.')}
        label={t('Video name')}
        initial={item.title || ''}
        maxLength={TITLE_MAX}
        submitLabel={t('Save')}
        onSubmit={(name) => rename(item.report_id, name)}
      />
    </li>
  )
}

export default function ProjectPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { projectId: raw = '' } = useParams()
  const projectId = Number(raw)
  const valid = Number.isInteger(projectId) && projectId > 0
  const projects = useProjects()
  const project = projects.data?.find((p) => p.id === projectId)
  const videos = useHistory('', 200, valid ? projectId : -1)
  const renameProject = useRenameProject()
  const deleteProject = useDeleteProject()
  const [editing, setEditing] = useState(false)
  useDocumentTitle(project?.name)

  if (!valid || (projects.data && !project)) {
    return (
      <MessagePage title={t('Not found')} message={t('This project is not in your account.')} />
    )
  }
  if (!project) {
    return (
      <div className="mx-auto max-w-3xl space-y-6 px-4 py-10 sm:px-6" aria-hidden>
        <Skeleton className="h-10 w-1/2" />
        <Skeleton className="h-24 w-full rounded-xl" />
      </div>
    )
  }

  const items = videos.data ?? []
  return (
    <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
      <header className="flex flex-wrap items-start gap-4">
        <span className="flex size-12 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand">
          <Folder className="size-6" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
            {t('Project')}
          </p>
          {editing ? (
            <InlineRename
              value={project.name}
              label={t('Project name')}
              maxLength={PROJECT_NAME_MAX}
              onSave={(name) =>
                renameProject.mutateAsync({ id: project.id, name }).catch((e: unknown) => {
                  toast.error(
                    e instanceof ApiError ? e.message : t('Something went wrong. Try again.'),
                  )
                  throw e
                })
              }
              onDone={() => setEditing(false)}
              className="mt-1 h-10 text-2xl font-semibold md:text-2xl"
            />
          ) : (
            <h1 className="group mt-0.5 flex items-center gap-2 text-3xl font-semibold tracking-tight">
              <span className="truncate">{project.name}</span>
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label={t('Rename the project')}
                title={t('Rename the project')}
                onClick={() => setEditing(true)}
                className="text-muted-foreground"
              >
                <Pencil />
              </Button>
            </h1>
          )}
          <p className="mt-1 text-sm text-muted-foreground">
            {project.report_count === 1
              ? t('1 video')
              : t('{{n}} videos', { n: project.report_count })}
          </p>
        </div>
        <AlertDialog>
          <AlertDialogTrigger asChild>
            <Button variant="outline" size="sm" className="text-destructive">
              <Trash2 />
              {t('Delete the project')}
            </Button>
          </AlertDialogTrigger>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>
                {t('Delete the project “{{name}}”?', { name: project.name })}
              </AlertDialogTitle>
              <AlertDialogDescription>
                {t('Its videos are not deleted: they stay in your history.')}
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>{t('Cancel')}</AlertDialogCancel>
              <Button
                variant="destructive"
                disabled={deleteProject.isPending}
                onClick={() =>
                  deleteProject.mutate(project.id, {
                    onSuccess: () => {
                      toast.success(t('Project deleted.'))
                      navigate('/history', { replace: true })
                    },
                  })
                }
              >
                {t('Delete')}
              </Button>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </header>

      <div className="mt-8" aria-busy={videos.isFetching}>
        {videos.isPending ? (
          <div className="space-y-3" aria-hidden>
            {[0, 1].map((i) => (
              <Skeleton key={i} className="h-24 w-full rounded-xl" />
            ))}
          </div>
        ) : items.length ? (
          <ul className="space-y-3">
            {items.map((item) => (
              <ProjectVideo key={item.report_id} item={item} />
            ))}
          </ul>
        ) : (
          <div className="flex flex-col items-center rounded-2xl border border-dashed px-6 py-16 text-center">
            <span className="flex size-12 items-center justify-center rounded-full bg-muted text-muted-foreground">
              <FolderOpen className="size-6" aria-hidden />
            </span>
            <p className="mt-4 font-medium">{t('This project is empty.')}</p>
            <p className="mt-1 max-w-sm text-sm text-muted-foreground">
              {t('Add a video with the folder icon next to it, in the sidebar.')}
            </p>
            <Button asChild variant="outline" className="mt-5">
              <Link to="/history">{t('Open the history')}</Link>
            </Button>
          </div>
        )}
      </div>
    </div>
  )
}
