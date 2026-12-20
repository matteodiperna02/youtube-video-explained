import { useQuery } from '@tanstack/react-query'
import {
  Braces,
  Check,
  Clock,
  Copy,
  Download,
  ExternalLink,
  FileCode,
  FileText,
  Folder,
  Globe,
  List,
  Loader2,
  Play,
  Trash2,
  TriangleAlert,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'

import { ApiError, type Report, reportFileUrl } from '@/api/client'
import {
  fetchReportMarkdown,
  useAnalyze,
  useEntry,
  useForgetReport,
  useProjects,
  useReport,
} from '@/api/queries'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@/components/ui/alert-dialog'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Skeleton } from '@/components/ui/skeleton'
import { useDocumentTitle } from '@/hooks/use-document-title'
import { REPORT_LABELS, SUMMARY_LANGUAGE_NAMES, type SummaryLanguage } from '@/i18n/report'
import { formatTimestamp } from '@/lib/format'
import { cn } from '@/lib/utils'
import { MessagePage } from '@/pages/ErrorPage'

const OTHER_LANGUAGE_LABEL: Record<SummaryLanguage, string> = {
  it: 'Riassunto in italiano',
  en: 'Summary in English',
}

const reducedMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

/** The YouTube player is a thumbnail until the user asks for the video, so YouTube (and its
 * cookies) is contacted only then. `start` changes when a timestamp is clicked. */
function Player({
  report,
  start,
  onPlay,
}: {
  report: Report
  start: number | null
  onPlay: (seconds: number) => void
}) {
  const { t } = useTranslation()
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (start === null || !box.current) return
    // On wide screens the player stays beside the text: scroll only if it is out of sight.
    const rect = box.current.getBoundingClientRect()
    if (rect.top < 0 || rect.bottom > window.innerHeight) {
      box.current.scrollIntoView({ behavior: reducedMotion() ? 'auto' : 'smooth', block: 'center' })
    }
  }, [start])
  const video = report.video
  return (
    <div ref={box} className="aspect-video overflow-hidden rounded-xl border bg-black shadow-sm">
      {start === null ? (
        <a
          href={video.url}
          onClick={(event) => {
            event.preventDefault()
            onPlay(0)
          }}
          className="group relative block size-full"
        >
          <img src={video.thumbnail_url} alt="" className="size-full object-cover opacity-95" />
          <span className="absolute inset-0 flex items-center justify-center bg-black/10 transition-colors group-hover:bg-black/25">
            <span className="flex size-14 items-center justify-center rounded-full bg-white/95 text-brand shadow-lg transition-transform group-hover:scale-105">
              <Play className="size-6 translate-x-0.5 fill-current" aria-hidden />
            </span>
          </span>
          <span className="sr-only">{t('Play the video')}</span>
        </a>
      ) : (
        <iframe
          key={start}
          src={`https://www.youtube-nocookie.com/embed/${video.id}?autoplay=1${start ? `&start=${start}` : ''}`}
          title={video.title}
          allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
          allowFullScreen
          className="size-full"
        />
      )}
    </div>
  )
}

/** The contents list marks the part of the report being read. */
function useActiveSection(ids: string[]) {
  const [active, setActive] = useState<string | null>(ids[0] ?? null)
  const key = ids.join('|')
  useEffect(() => {
    if (!('IntersectionObserver' in window)) return
    const targets = key
      .split('|')
      .map((id) => document.getElementById(id))
      .filter((el): el is HTMLElement => el !== null)
    const visible = new Set<Element>()
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((e) =>
          e.isIntersecting ? visible.add(e.target) : visible.delete(e.target),
        )
        const first = targets.find((el) => visible.has(el))
        if (first) setActive(first.id)
      },
      { rootMargin: '0px 0px -60% 0px' },
    )
    targets.forEach((el) => observer.observe(el))
    return () => observer.disconnect()
  }, [key])
  return active
}

function Toolbar({ report, reportId }: { report: Report; reportId: number }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const analyze = useAnalyze()
  const markdown = useQuery({
    queryKey: ['report-md', reportId],
    queryFn: () => fetchReportMarkdown(reportId),
    staleTime: Infinity,
  })
  const [copied, setCopied] = useState(false)
  const other: SummaryLanguage = report.summary.language === 'it' ? 'en' : 'it'

  async function copy() {
    try {
      const text = markdown.data ?? (await fetchReportMarkdown(reportId))
      await navigator.clipboard.writeText(text)
      setCopied(true)
      toast.success(t('Copied to the clipboard.'))
      setTimeout(() => setCopied(false), 2500)
    } catch {
      toast.error(t('Copy not allowed by the browser: use Download.'))
    }
  }

  return (
    <div className="mt-5 flex flex-wrap items-center gap-2">
      <Button variant="outline" size="sm" onClick={copy}>
        {copied ? <Check /> : <Copy />}
        {t('Copy summary (Markdown)')}
      </Button>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="outline" size="sm">
            <Download />
            {t('Download')}
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="min-w-44">
          <DropdownMenuItem asChild>
            <a href={reportFileUrl(reportId, 'pdf')} download>
              <FileText />
              PDF
            </a>
          </DropdownMenuItem>
          <DropdownMenuItem asChild>
            <a href={reportFileUrl(reportId, 'md')} download>
              <FileCode />
              Markdown (.md)
            </a>
          </DropdownMenuItem>
          <DropdownMenuItem asChild>
            <a href={reportFileUrl(reportId, 'json')} download>
              <Braces />
              JSON
            </a>
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <Button
        variant="outline"
        size="sm"
        lang={other}
        disabled={analyze.isPending}
        onClick={() =>
          analyze.mutate(
            { url: report.video.url, language: other },
            {
              onSuccess: (result) =>
                result.from_cache && result.report_id
                  ? navigate(`/reports/${result.report_id}`)
                  : result.job_id && navigate(`/jobs/${result.job_id}`),
              onError: (error) =>
                toast.error(
                  error instanceof ApiError ? error.message : t('The analysis did not succeed.'),
                ),
            },
          )
        }
      >
        {analyze.isPending ? <Loader2 className="animate-spin" /> : <Globe />}
        {OTHER_LANGUAGE_LABEL[other]}
      </Button>
    </div>
  )
}

function RemoveFromHistory({ reportId }: { reportId: number }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const forget = useForgetReport()
  return (
    <section className="mt-16 flex flex-col gap-2 border-t pt-6 sm:flex-row sm:items-center sm:justify-between">
      <p className="text-sm text-muted-foreground">
        {t('The report stays available if you analyze the video again.')}
      </p>
      <AlertDialog>
        <AlertDialogTrigger asChild>
          <Button variant="destructive" size="sm" className="w-fit">
            <Trash2 />
            {t('Remove from history')}
          </Button>
        </AlertDialogTrigger>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t('Remove from history')}</AlertDialogTitle>
            <AlertDialogDescription>
              {t(
                'Remove this video from your history? The report stays available if you analyze the video again.',
              )}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{t('Cancel')}</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={() =>
                forget.mutate(reportId, {
                  onSuccess: () => {
                    toast.success(t('Removed from your history.'))
                    navigate('/history', { replace: true })
                  },
                })
              }
            >
              {t('Remove')}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  )
}

function ReportSkeleton() {
  return (
    <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6" aria-hidden>
      <Skeleton className="h-9 w-3/4" />
      <Skeleton className="mt-3 h-5 w-1/3" />
      <div className="mt-10 grid gap-10 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="space-y-4">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-40 w-full" />
        </div>
        <Skeleton className="aspect-video w-full" />
      </div>
    </div>
  )
}

export default function ReportPage() {
  const { t, i18n } = useTranslation()
  const { reportId: raw = '' } = useParams()
  const reportId = Number(raw)
  const valid = Number.isInteger(reportId) && reportId > 0
  const query = useReport(valid ? reportId : 0)
  const [start, setStart] = useState<number | null>(null)
  const report = query.data
  // The name the user gave the video, and its project (TODO item 7).
  const entry = useEntry(valid ? reportId : 0).data
  const projects = useProjects()
  const project = projects.data?.find((p) => p.id === entry?.project_id)
  const shownTitle = entry?.title || report?.video.title
  useDocumentTitle(shownTitle)

  const sections = report?.summary.sections ?? []
  const ids = report
    ? [
        'tldr',
        ...(report.summary.key_points.length ? ['key-points'] : []),
        ...sections.map((_, i) => `section-${i + 1}`),
        'conclusions',
      ]
    : []
  const active = useActiveSection(ids)

  if (!valid || (query.error instanceof ApiError && query.error.status === 404)) {
    return <MessagePage title={t('Not found')} message={t('This report is not in your account.')} />
  }
  if (query.isError) {
    return (
      <MessagePage
        icon="error"
        title={t('Something went wrong')}
        message={t('The page could not be shown. Reload it, or try again in a minute.')}
      />
    )
  }
  if (!report) return <ReportSkeleton />

  const language = report.summary.language
  const L = REPORT_LABELS[language]
  const { video, summary, meta } = report

  const tocLink = (id: string, label: React.ReactNode, nested = false) => (
    <a
      href={`#${id}`}
      aria-current={active === id ? 'true' : undefined}
      className={cn(
        'block rounded-md border-l-2 border-transparent py-1 pr-2 text-sm text-muted-foreground transition-colors hover:text-foreground',
        nested ? 'pl-5' : 'pl-3',
        active === id && 'border-brand font-medium text-foreground',
      )}
    >
      {label}
    </a>
  )

  return (
    <article className="mx-auto max-w-6xl px-4 py-10 sm:px-6" lang={language}>
      <header>
        {project && (
          <Link
            to={`/projects/${project.id}`}
            lang={i18n.language}
            className="mb-3 inline-flex items-center gap-1.5 rounded-md text-sm font-medium text-brand hover:underline"
          >
            <Folder className="size-4" aria-hidden />
            {project.name}
          </Link>
        )}
        <h1 className="text-3xl leading-tight font-semibold tracking-tight sm:text-4xl">
          {shownTitle}
        </h1>
        {shownTitle !== video.title && (
          <p className="mt-2 text-sm text-muted-foreground" lang={i18n.language}>
            {t('On YouTube: {{title}}', { title: video.title })}
          </p>
        )}
        <p className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-sm text-muted-foreground">
          {video.channel && <span className="font-medium text-foreground">{video.channel}</span>}
          {video.duration_seconds ? (
            <span className="inline-flex items-center gap-1 tabular-nums">
              <Clock className="size-3.5" aria-hidden />
              {formatTimestamp(video.duration_seconds)}
            </span>
          ) : null}
          <Badge variant="secondary">{SUMMARY_LANGUAGE_NAMES[language]}</Badge>
          <a
            href={video.url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 hover:text-foreground"
          >
            {L.watch}
            <ExternalLink className="size-3.5" aria-hidden />
          </a>
        </p>
        {/* Tools in the language of the interface (the summary may be in another one). */}
        <div lang={i18n.language}>
          <Toolbar report={report} reportId={reportId} />
        </div>
      </header>

      <div className="mt-10 grid gap-10 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <aside className="lg:order-2">
          <div className="space-y-6 lg:sticky lg:top-20">
            <Player report={report} start={start} onPlay={setStart} />
            <nav aria-labelledby="toc-title" className="hidden lg:block">
              <h2
                id="toc-title"
                className="mb-2 flex items-center gap-1.5 text-xs font-medium tracking-wide text-muted-foreground uppercase"
              >
                <List className="size-3.5" aria-hidden />
                {L.contents}
              </h2>
              <ol className="max-h-[calc(100dvh-24rem)] space-y-0.5 overflow-y-auto">
                <li>{tocLink('tldr', L.tldr)}</li>
                {summary.key_points.length > 0 && <li>{tocLink('key-points', L.key_points)}</li>}
                {sections.length > 0 && (
                  <li>
                    <span className="block py-1 pl-3 text-sm font-medium">{L.sections}</span>
                    <ol>
                      {sections.map((s, i) => (
                        <li key={i}>
                          {tocLink(
                            `section-${i + 1}`,
                            <>
                              <span className="mr-1.5 font-mono text-xs tabular-nums">
                                {formatTimestamp(s.start_seconds)}
                              </span>
                              {s.title}
                            </>,
                            true,
                          )}
                        </li>
                      ))}
                    </ol>
                  </li>
                )}
                <li>{tocLink('conclusions', L.conclusions)}</li>
              </ol>
            </nav>
          </div>
        </aside>

        <div className="min-w-0 lg:order-1">
          {(meta.transcript_auto_generated || meta.low_speech) && (
            <div className="mb-6 space-y-2">
              {meta.transcript_auto_generated && <Notice>{L.auto_subs}</Notice>}
              {meta.low_speech && <Notice>{L.low_speech}</Notice>}
            </div>
          )}

          <section
            id="tldr"
            className="scroll-mt-20 rounded-2xl border bg-brand-soft/40 p-5 sm:p-6"
          >
            <h2 className="text-xs font-semibold tracking-wide text-brand uppercase">{L.tldr}</h2>
            <p className="mt-2 text-lg leading-relaxed">{summary.tldr}</p>
          </section>

          {summary.key_points.length > 0 && (
            <section id="key-points" className="mt-10 scroll-mt-20">
              <h2 className="text-xl font-semibold tracking-tight">{L.key_points}</h2>
              <ul className="mt-4 space-y-3">
                {summary.key_points.map((point, i) => (
                  <li key={i} className="flex gap-3 leading-relaxed">
                    <span className="mt-1 flex size-5 shrink-0 items-center justify-center rounded-full bg-brand-soft text-brand">
                      <Check className="size-3.5" aria-hidden />
                    </span>
                    <span>{point}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {sections.length > 0 && (
            <section id="sections" className="mt-12">
              <h2 className="text-xl font-semibold tracking-tight">{L.sections}</h2>
              <div className="mt-4 space-y-8">
                {sections.map((s, i) => (
                  <div key={i} id={`section-${i + 1}`} className="scroll-mt-20">
                    <h3 className="flex items-start gap-3 text-base font-semibold">
                      <a
                        href={`${video.url}&t=${s.start_seconds}s`}
                        onClick={(event) => {
                          event.preventDefault()
                          setStart(s.start_seconds)
                        }}
                        aria-label={`${formatTimestamp(s.start_seconds)}: ${L.play_from_here}`}
                        className="mt-px inline-flex shrink-0 items-center gap-1 rounded-md bg-brand-soft px-2 py-0.5 font-mono text-xs text-brand tabular-nums transition-colors hover:bg-brand hover:text-brand-foreground"
                      >
                        <Play className="size-3 fill-current" aria-hidden />
                        {formatTimestamp(s.start_seconds)}
                      </a>
                      <span>{s.title}</span>
                    </h3>
                    <p className="mt-2 leading-relaxed text-foreground/90">{s.content}</p>
                  </div>
                ))}
              </div>
            </section>
          )}

          <section id="conclusions" className="mt-12 scroll-mt-20">
            <h2 className="text-xl font-semibold tracking-tight">{L.conclusions}</h2>
            <p className="mt-3 leading-relaxed">{summary.conclusions}</p>
          </section>

          <details className="group mt-10 rounded-xl border p-4">
            <summary className="cursor-pointer text-sm font-medium">{L.description}</summary>
            {video.description ? (
              <p className="mt-3 text-sm whitespace-pre-line text-muted-foreground">
                {video.description}
              </p>
            ) : (
              <p className="mt-3 text-sm text-muted-foreground italic">{L.no_description}</p>
            )}
          </details>

          <p className="mt-8 text-xs text-muted-foreground">
            {L.generated} {meta.model} · prompt {meta.prompt_version} ·{' '}
            {meta.created_at.slice(0, 10)}
          </p>

          <div lang={i18n.language}>
            <RemoveFromHistory reportId={reportId} />
          </div>
        </div>
      </div>
    </article>
  )
}

function Notice({ children }: { children: React.ReactNode }) {
  return (
    <p className="flex items-start gap-2 rounded-xl border border-warning/30 bg-warning-soft px-4 py-3 text-sm">
      <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
      <span>{children}</span>
    </p>
  )
}
