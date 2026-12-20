/**
 * Actions on a video of the user's history (TODO item 7): rename (pencil), move to a
 * project (folder), delete (trash). The name and the project are the user's: the shared
 * report keeps the title of the video.
 */
import { Check, FolderInput, FolderMinus, FolderPlus, Pencil, Trash2 } from 'lucide-react'
import { type FormEvent, type KeyboardEvent, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation, useNavigate } from 'react-router'
import { toast } from 'sonner'

import { ApiError, type HistoryItem } from '@/api/client'
import { useCreateProject, useForgetReport, useProjects, useUpdateEntry } from '@/api/queries'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { PROJECT_NAME_MAX } from '@/lib/limits'
import { cn } from '@/lib/utils'

const errorText = (error: unknown, fallback: string) =>
  error instanceof ApiError ? error.message : fallback

/** A name edited in place: Enter or leaving the field saves, Escape cancels. */
export function InlineRename({
  value,
  label,
  maxLength,
  onSave,
  onDone,
  className,
}: {
  value: string
  label: string
  maxLength: number
  onSave: (name: string) => Promise<unknown>
  onDone: () => void
  className?: string
}) {
  const [text, setText] = useState(value)
  const ref = useRef<HTMLInputElement>(null)
  const finished = useRef(false)
  useEffect(() => ref.current?.select(), [])

  async function save() {
    if (finished.current) return
    finished.current = true
    if (text.trim() !== value.trim()) {
      try {
        await onSave(text)
      } catch {
        // The caller shows the error; the old name stays.
      }
    }
    onDone()
  }
  function keyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Enter') {
      event.preventDefault()
      void save()
    } else if (event.key === 'Escape') {
      event.preventDefault()
      finished.current = true
      onDone()
    }
  }
  return (
    <Input
      ref={ref}
      autoFocus
      value={text}
      maxLength={maxLength}
      aria-label={label}
      onChange={(e) => setText(e.target.value)}
      onKeyDown={keyDown}
      onBlur={() => void save()}
      className={className}
    />
  )
}

interface NameDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description?: string
  label: string
  initial?: string
  maxLength: number
  submitLabel: string
  onSubmit: (name: string) => Promise<unknown>
}

/** A small form for one name: new project, rename a project or a video. */
export function NameDialog(props: NameDialogProps) {
  return (
    <AlertDialog open={props.open} onOpenChange={props.onOpenChange}>
      <AlertDialogContent>
        {/* Mounted at every opening: the field starts from `initial` each time. */}
        <NameForm {...props} />
      </AlertDialogContent>
    </AlertDialog>
  )
}

function NameForm({
  onOpenChange,
  title,
  description,
  label,
  initial = '',
  maxLength,
  submitLabel,
  onSubmit,
}: NameDialogProps) {
  const { t } = useTranslation()
  const [name, setName] = useState(initial)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!name.trim()) {
      setError(t('Enter a name.'))
      return
    }
    setBusy(true)
    try {
      await onSubmit(name.trim())
      onOpenChange(false)
    } catch (e) {
      setError(errorText(e, t('Something went wrong. Try again.')))
      setBusy(false)
    }
  }
  return (
    <form onSubmit={submit} className="grid gap-4" noValidate>
      <AlertDialogHeader>
        <AlertDialogTitle>{title}</AlertDialogTitle>
        {description && <AlertDialogDescription>{description}</AlertDialogDescription>}
      </AlertDialogHeader>
      <div className="grid gap-1.5">
        <Input
          autoFocus
          value={name}
          maxLength={maxLength}
          aria-label={label}
          placeholder={label}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? 'name-dialog-error' : undefined}
          onChange={(e) => {
            setName(e.target.value)
            setError(null)
          }}
          className="h-10"
        />
        {error && (
          <p id="name-dialog-error" className="text-sm text-destructive">
            {error}
          </p>
        )}
      </div>
      <AlertDialogFooter>
        <AlertDialogCancel type="button">{t('Cancel')}</AlertDialogCancel>
        <Button type="submit" disabled={busy}>
          {submitLabel}
        </Button>
      </AlertDialogFooter>
    </form>
  )
}

/** Confirmation, then the video leaves the history (the cached report stays). */
export function DeleteVideoDialog({
  item,
  open,
  onOpenChange,
}: {
  item: HistoryItem
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const { t } = useTranslation()
  const forget = useForgetReport()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const title = item.title || item.youtube_id
  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{t('Delete “{{title}}”?', { title })}</AlertDialogTitle>
          <AlertDialogDescription>
            {t(
              'It leaves your history, with the name you gave it and its project. You can analyze the video again at no cost.',
            )}
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>{t('Cancel')}</AlertDialogCancel>
          <Button
            variant="destructive"
            disabled={forget.isPending}
            onClick={() =>
              forget.mutate(item.report_id, {
                onSuccess: () => {
                  onOpenChange(false)
                  toast.success(t('Removed from your history.'))
                  if (pathname === `/reports/${item.report_id}`) {
                    navigate('/history', { replace: true })
                  }
                },
                onError: (e) => toast.error(errorText(e, t('Something went wrong. Try again.'))),
              })
            }
          >
            {t('Delete')}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}

function IconButton({
  label,
  children,
  className,
  ...props
}: React.ComponentProps<'button'> & { label: string }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button
          type="button"
          aria-label={label}
          className={cn(
            'flex size-6 items-center justify-center rounded-md text-muted-foreground transition-colors outline-none hover:bg-foreground/10 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/60 [&_svg]:size-3.5',
            className,
          )}
          {...props}
        >
          {children}
        </button>
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  )
}

/** Folder menu: the user's projects (the current one checked), out of the project,
 * or a new project with the video in it. */
function MoveMenu({
  item,
  onOpenChange,
}: {
  item: HistoryItem
  onOpenChange?: (o: boolean) => void
}) {
  const { t } = useTranslation()
  const projects = useProjects()
  const update = useUpdateEntry()
  const create = useCreateProject()
  const [creating, setCreating] = useState(false)

  function move(projectId: number | null, name?: string) {
    update.mutate(
      { reportId: item.report_id, project_id: projectId },
      {
        onSuccess: () =>
          toast.success(
            projectId === null
              ? t('Removed from the project.')
              : t('Moved to “{{name}}”.', { name }),
          ),
        onError: (e) => toast.error(errorText(e, t('Something went wrong. Try again.'))),
      },
    )
  }

  return (
    <>
      <DropdownMenu onOpenChange={onOpenChange}>
        <Tooltip>
          <TooltipTrigger asChild>
            <DropdownMenuTrigger asChild>
              <button
                type="button"
                aria-label={t('Move to a project')}
                className="flex size-6 items-center justify-center rounded-md text-muted-foreground transition-colors outline-none hover:bg-foreground/10 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/60 data-[state=open]:bg-foreground/10 data-[state=open]:text-foreground [&_svg]:size-3.5"
              >
                <FolderInput />
              </button>
            </DropdownMenuTrigger>
          </TooltipTrigger>
          <TooltipContent>{t('Move to a project')}</TooltipContent>
        </Tooltip>
        <DropdownMenuContent align="end" collisionPadding={8} className="w-56">
          <DropdownMenuLabel className="text-xs text-muted-foreground">
            {t('Move to a project')}
          </DropdownMenuLabel>
          {projects.data?.map((project) => (
            <DropdownMenuItem
              key={project.id}
              disabled={project.id === item.project_id}
              onSelect={() => move(project.id, project.name)}
            >
              <span className="flex-1 truncate">{project.name}</span>
              {project.id === item.project_id && <Check className="text-brand" />}
            </DropdownMenuItem>
          ))}
          {projects.data?.length ? <DropdownMenuSeparator /> : null}
          <DropdownMenuItem onSelect={() => setCreating(true)}>
            <FolderPlus />
            {t('New project…')}
          </DropdownMenuItem>
          {item.project_id != null && (
            <DropdownMenuItem onSelect={() => move(null)}>
              <FolderMinus />
              {t('Remove from the project')}
            </DropdownMenuItem>
          )}
        </DropdownMenuContent>
      </DropdownMenu>
      <NameDialog
        open={creating}
        onOpenChange={setCreating}
        title={t('New project')}
        description={t('“{{title}}” will be moved into it.', {
          title: item.title || item.youtube_id,
        })}
        label={t('Project name')}
        maxLength={PROJECT_NAME_MAX}
        submitLabel={t('Create')}
        onSubmit={async (name) => {
          const project = await create.mutateAsync(name)
          move(project.id, project.name)
        }}
      />
    </>
  )
}

/** Pencil, folder and trash for one video. `onRename` edits the name (in place in the
 * sidebar, in a dialog elsewhere). */
export function VideoActions({
  item,
  onRename,
  onMenuOpenChange,
  className,
}: {
  item: HistoryItem
  onRename: () => void
  onMenuOpenChange?: (open: boolean) => void
  className?: string
}) {
  const { t } = useTranslation()
  const [deleting, setDeleting] = useState(false)
  return (
    <div className={cn('flex items-center gap-0.5', className)}>
      <IconButton label={t('Rename')} onClick={onRename}>
        <Pencil />
      </IconButton>
      <MoveMenu item={item} onOpenChange={onMenuOpenChange} />
      <IconButton
        label={t('Delete')}
        onClick={() => setDeleting(true)}
        className="hover:bg-destructive/10 hover:text-destructive"
      >
        <Trash2 />
      </IconButton>
      <DeleteVideoDialog item={item} open={deleting} onOpenChange={setDeleting} />
    </div>
  )
}
