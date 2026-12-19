import { Check, CircleAlert, Clock, ExternalLink, Globe, Loader2, RotateCcw, X } from 'lucide-react'
import type { TFunction } from 'i18next'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'

import { type Analysis, ApiError } from '@/api/client'
import { isActive, useAnalyze, useJob, useJobFinished } from '@/api/queries'
import { VideoThumb } from '@/components/VideoThumb'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useDocumentTitle } from '@/hooks/use-document-title'
import { SUMMARY_LANGUAGE_NAMES } from '@/i18n/report'
import { formatTimestamp } from '@/lib/format'
import { cn } from '@/lib/utils'
import { watchUrl } from '@/lib/youtube'
import { MessagePage } from '@/pages/ErrorPage'

type Progress = NonNullable<Analysis['progress']>
type Stage = Progress['steps'][number]['stage']
type StepKey = 'queue' | Stage
type StepState = 'done' | 'current' | 'failed' | 'pending'

interface TimelineStep {
  key: StepKey
  label: string
  hint: string
  state: StepState
  /** Real start and end (ISO), when known: the time shown next to the step. */
  start?: string | null
  end?: string | null
}

/** Ticks every second while the job runs, for the timers. */
function useNow(active: boolean) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!active) return
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [active])
  return now
}

const seconds = (from: string, to: string | number) =>
  Math.max(0, ((typeof to === 'number' ? to : Date.parse(to)) - Date.parse(from)) / 1000)

/**
 * The stages the job really went through, from `progress` (TODO item 4): the queue,
 * video details, transcript, then one summary call or the parts of a long video and
 * their combination, then saving. A stage not reached yet is "pending"; nothing is
 * estimated.
 */
function buildTimeline(job: Analysis, t: TFunction): TimelineStep[] {
  const progress = job.progress
  const steps = progress?.steps ?? []
  const reached = steps.map((s) => s.stage)
  const failed = job.status === 'error'
  const long = reached.includes('map')
  const total = progress?.chunks_total ?? 0

  const plan: { key: StepKey; label: string; hint: string }[] = [
    {
      key: 'queue',
      label: t('In the queue'),
      hint: t('Other analyses are finishing first.'),
    },
    {
      key: 'metadata',
      label: t('Video details'),
      hint: t('Title, channel and length from YouTube.'),
    },
    {
      key: 'transcript',
      label: t('Transcript'),
      hint: t('Downloading the subtitles of the video.'),
    },
    ...(long
      ? [
          {
            key: 'map' as const,
            label: t('Summary of the parts'),
            hint: t('Long video: {{parts}} parts summarized in parallel.', { parts: total }),
          },
          {
            key: 'combine' as const,
            label: t('Joining the parts'),
            hint: t('One report from the notes of every part.'),
          },
        ]
      : [
          {
            key: 'summarize' as const,
            label: t('Summary'),
            hint: t('The AI reads the whole transcript and writes the report.'),
          },
        ]),
    { key: 'save', label: t('Saving the report'), hint: t('In your history, ready to open.') },
  ]

  // Index in `plan` of the stage the job is in now (the queue until the worker starts).
  const current = progress?.stage
    ? plan.findIndex((p) => p.key === progress.stage)
    : job.status === 'queued' || failed
      ? 0
      : 1 // running, progress not known (e.g. right after a restart)
  return plan.map((p, index) => {
    const at = steps.findIndex((s) => s.stage === p.key)
    const start = p.key === 'queue' ? job.created_at : steps[at]?.started_at
    let end: string | null | undefined =
      p.key === 'queue' ? steps[0]?.started_at : steps[at + 1]?.started_at
    let state: StepState = 'pending'
    if (index < current) state = 'done'
    else if (index === current) state = failed ? 'failed' : 'current'
    if (state === 'failed') end = job.updated_at // how long it ran before stopping
    return { ...p, state, start, end }
  })
}

function StepIcon({ state }: { state: StepState }) {
  return (
    <span
      className={cn(
        'relative z-10 flex size-7 shrink-0 items-center justify-center rounded-full border bg-card transition-colors',
        state === 'done' && 'border-brand bg-brand text-brand-foreground',
        state === 'current' && 'border-brand text-brand ring-4 ring-brand-soft',
        state === 'failed' && 'border-destructive bg-destructive text-white',
        state === 'pending' && 'text-muted-foreground',
      )}
    >
      {state === 'done' && <Check className="size-4" aria-hidden />}
      {state === 'current' && <Loader2 className="size-4 motion-safe:animate-spin" aria-hidden />}
      {state === 'failed' && <X className="size-4" aria-hidden />}
      {state === 'pending' && <span className="size-1.5 rounded-full bg-current" />}
    </span>
  )
}

/** Real count of the parts of a long video: one segment per part. */
function PartsMeter({ done, total }: { done: number; total: number }) {
  const { t } = useTranslation()
  return (
    <div className="mt-3">
      <div
        role="progressbar"
        aria-label={t('Parts summarized')}
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={done}
        aria-valuetext={t('{{done}} of {{total}} parts', { done, total })}
        className="flex gap-1"
      >
        {Array.from({ length: total }, (_, i) => (
          <span
            key={i}
            className={cn(
              'h-1.5 flex-1 rounded-full transition-colors duration-500',
              i < done ? 'bg-brand' : 'bg-muted',
            )}
          />
        ))}
      </div>
      <p className="mt-1.5 text-xs text-muted-foreground tabular-nums">
        {t('{{done}} of {{total}} parts', { done, total })}
      </p>
    </div>
  )
}

function Timeline({ job, now }: { job: Analysis; now: number }) {
  const { t } = useTranslation()
  const steps = buildTimeline(job, t)
  const progress = job.progress
  return (
    <ol aria-label={t('Progress')} className="relative">
      {steps.map((step, index) => {
        const last = index === steps.length - 1
        const time =
          step.start && (step.end || step.state === 'current')
            ? formatTimestamp(seconds(step.start, step.end ?? now))
            : null
        return (
          <li
            key={step.key}
            aria-current={step.state === 'current' ? 'step' : undefined}
            className="relative flex gap-4 pb-6 last:pb-0"
          >
            {!last && (
              <span
                aria-hidden
                className={cn(
                  'absolute top-7 bottom-0 left-3.5 w-px -translate-x-1/2',
                  step.state === 'done' ? 'bg-brand' : 'bg-border',
                )}
              />
            )}
            <StepIcon state={step.state} />
            <div className="min-w-0 flex-1 pt-0.5">
              <div className="flex items-baseline justify-between gap-3">
                <p
                  className={cn(
                    'text-sm',
                    step.state === 'pending' && 'text-muted-foreground',
                    (step.state === 'current' || step.state === 'failed') && 'font-medium',
                    step.state === 'failed' && 'text-destructive',
                  )}
                >
                  {step.label}
                  <span className="sr-only">
                    {' '}
                    ({step.state === 'done' && t('done')}
                    {step.state === 'current' && t('in progress')}
                    {step.state === 'failed' && t('stopped here')}
                    {step.state === 'pending' && t('to do')})
                  </span>
                </p>
                {time && (
                  <span aria-hidden className="text-xs text-muted-foreground tabular-nums">
                    {time}
                  </span>
                )}
              </div>
              {(step.state === 'current' || step.state === 'failed') && (
                <p className="mt-0.5 text-sm text-muted-foreground">{step.hint}</p>
              )}
              {step.key === 'map' && progress?.chunks_total ? (
                step.state === 'current' || step.state === 'failed' ? (
                  <PartsMeter done={progress.chunks_done} total={progress.chunks_total} />
                ) : step.state === 'done' ? (
                  <p className="mt-0.5 text-xs text-muted-foreground tabular-nums">
                    {t('{{done}} of {{total}} parts', {
                      done: progress.chunks_total,
                      total: progress.chunks_total,
                    })}
                  </p>
                ) : null
              ) : null}
            </div>
          </li>
        )
      })}
    </ol>
  )
}

/** The sentence read by screen readers when the stage changes (the timers are not). */
function stageSentence(job: Analysis, t: TFunction): string {
  const progress = job.progress
  switch (progress?.stage) {
    case 'metadata':
      return t('Reading the video details…')
    case 'transcript':
      return t('Downloading the transcript…')
    case 'summarize':
      return t('Writing the summary…')
    case 'map':
      return t('Summarizing the parts: {{done}} of {{total}}…', {
        done: progress.chunks_done,
        total: progress.chunks_total ?? 0,
      })
    case 'combine':
      return t('Joining the parts…')
    case 'save':
      return t('Saving the report…')
    default:
      return job.status === 'queued' ? t('Waiting to start…') : t('Starting…')
  }
}

export default function JobPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { jobId = '' } = useParams()
  const job = useJob(jobId.slice(0, 36))
  const finished = useJobFinished()
  const retry = useAnalyze()
  const data = job.data
  const failed = data?.status === 'error'
  const running = !!data && isActive(data.status)
  const now = useNow(running)
  const parts =
    data?.progress?.stage === 'map' && data.progress.chunks_total
      ? `${data.progress.chunks_done}/${data.progress.chunks_total} · `
      : ''
  useDocumentTitle(failed ? t('Analysis failed') : `${parts}${t('Analyzing a video')}`)

  // Done: straight to the report; the job page leaves the browser history.
  useEffect(() => {
    if (data?.status === 'done' && data.report_id) {
      finished()
      navigate(`/reports/${data.report_id}`, { replace: true })
    } else if (data?.status === 'error') {
      finished()
    }
  }, [data?.status, data?.report_id, navigate, finished])

  if (job.error instanceof ApiError && job.error.status === 404) {
    return (
      <MessagePage title={t('Not found')} message={t('This analysis is not in your account.')} />
    )
  }
  if (!data) {
    return (
      <div className="mx-auto max-w-3xl space-y-6 px-4 py-12 sm:px-6" aria-hidden>
        <div className="flex flex-col gap-5 sm:flex-row sm:items-center">
          <Skeleton className="aspect-video w-full sm:w-48" />
          <div className="flex-1 space-y-3">
            <Skeleton className="h-4 w-24" />
            <Skeleton className="h-7 w-3/4" />
            <Skeleton className="h-4 w-1/2" />
          </div>
        </div>
        <Skeleton className="h-72 w-full rounded-2xl" />
      </div>
    )
  }

  const languageName = SUMMARY_LANGUAGE_NAMES[data.language]
  const url = watchUrl(data.youtube_id)
  const video = data.progress?.video
  const sentence = stageSentence(data, t)

  return (
    <div className="mx-auto max-w-3xl px-4 py-12 sm:px-6">
      <header className="flex flex-col gap-5 sm:flex-row sm:items-center">
        <div className="relative w-full shrink-0 sm:w-48">
          <VideoThumb id={data.youtube_id} quality="hq" className="shadow-sm" />
          {running && (
            <span className="absolute inset-0 rounded-lg ring-2 ring-brand/60 ring-inset motion-safe:animate-pulse" />
          )}
        </div>
        <div className="min-w-0 flex-1">
          <p
            className={cn(
              'flex items-center gap-2 text-xs font-semibold tracking-wide uppercase',
              failed ? 'text-destructive' : 'text-brand',
            )}
          >
            {failed ? (
              <CircleAlert className="size-3.5" aria-hidden />
            ) : (
              <span className="relative flex size-2" aria-hidden>
                <span className="absolute inline-flex size-full rounded-full bg-brand opacity-60 motion-safe:animate-ping" />
                <span className="relative inline-flex size-2 rounded-full bg-brand" />
              </span>
            )}
            {failed ? t('Analysis failed') : t('Analyzing your video')}
          </p>
          <h1 className="mt-1.5 text-2xl leading-tight font-semibold tracking-tight text-balance">
            {video?.title ?? (
              <a
                href={url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex max-w-full items-center gap-1.5 text-xl font-medium text-muted-foreground hover:text-foreground"
              >
                <span className="truncate">youtube.com/watch?v={data.youtube_id}</span>
                <ExternalLink className="size-4 shrink-0 text-muted-foreground" aria-hidden />
              </a>
            )}
          </h1>
          <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
            {video?.channel && <span className="font-medium text-foreground">{video.channel}</span>}
            {video?.duration_seconds ? (
              <span className="inline-flex items-center gap-1 tabular-nums">
                <Clock className="size-3.5" aria-hidden />
                {formatTimestamp(video.duration_seconds)}
              </span>
            ) : null}
            <span className="inline-flex items-center gap-1">
              <Globe className="size-3.5" aria-hidden />
              {t('Summary in {{language}}', { language: languageName })}
            </span>
            {video && (
              <a
                href={url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 hover:text-foreground"
              >
                YouTube
                <ExternalLink className="size-3.5" aria-hidden />
              </a>
            )}
          </p>
        </div>
      </header>

      <section className="mt-8 rounded-2xl border bg-card shadow-sm">
        <div className="flex items-center justify-between gap-4 border-b px-5 py-4 sm:px-6">
          <p className="text-sm font-medium" aria-live="polite">
            {failed ? t('The analysis stopped.') : sentence}
          </p>
          {data.created_at && (
            <span
              aria-hidden
              className="inline-flex shrink-0 items-center gap-1 text-sm text-muted-foreground tabular-nums"
            >
              <Clock className="size-3.5" />
              {formatTimestamp(seconds(data.created_at, running ? now : (data.updated_at ?? now)))}
            </span>
          )}
        </div>
        <div className="px-5 py-6 sm:px-6">
          <Timeline job={data} now={now} />
        </div>
        {failed ? (
          <div role="alert" className="space-y-4 border-t px-5 py-5 sm:px-6">
            <p className="flex items-start gap-2 font-medium text-destructive">
              <CircleAlert className="mt-0.5 size-5 shrink-0" aria-hidden />
              {data.error?.message || t('The analysis did not succeed.')}
            </p>
            <div className="flex flex-wrap gap-3">
              <Button
                disabled={retry.isPending}
                onClick={() =>
                  retry.mutate(
                    { url, language: data.language },
                    {
                      onSuccess: (result) =>
                        result.from_cache && result.report_id
                          ? navigate(`/reports/${result.report_id}`, { replace: true })
                          : result.job_id && navigate(`/jobs/${result.job_id}`, { replace: true }),
                    },
                  )
                }
              >
                {retry.isPending ? <Loader2 className="animate-spin" /> : <RotateCcw />}
                {t('Try again')}
              </Button>
              <Button asChild variant="outline">
                <Link to="/">{t('Analyze another video')}</Link>
              </Button>
            </div>
            {retry.error instanceof ApiError && (
              <p className="text-sm text-destructive">{retry.error.message}</p>
            )}
          </div>
        ) : (
          <p className="rounded-b-2xl border-t bg-muted/40 px-5 py-4 text-sm text-muted-foreground sm:px-6">
            {t('It usually takes 10-60 seconds, up to 3 minutes for very long videos.')}{' '}
            {t('You can leave this page: the report will be in your history.')}{' '}
            <Link
              to="/history"
              className="font-medium text-foreground underline-offset-4 hover:underline"
            >
              {t('Open the history')}
            </Link>
          </p>
        )}
      </section>
    </div>
  )
}
