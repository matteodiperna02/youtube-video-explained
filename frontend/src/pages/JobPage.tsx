import { Check, CircleAlert, Clock, ExternalLink, Globe, Loader2, RotateCcw } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'

import { ApiError } from '@/api/client'
import { isActive, useAnalyze, useJob, useJobFinished } from '@/api/queries'
import { VideoThumb } from '@/components/VideoThumb'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useDocumentTitle } from '@/hooks/use-document-title'
import { SUMMARY_LANGUAGE_NAMES } from '@/i18n/report'
import { elapsedSince } from '@/lib/format'
import { cn } from '@/lib/utils'
import { watchUrl } from '@/lib/youtube'
import { MessagePage } from '@/pages/ErrorPage'

type Status = 'queued' | 'running' | 'done' | 'error'

/** Only the real states of the job: no invented percentages. */
function Stepper({ status }: { status: Status }) {
  const { t } = useTranslation()
  const steps = [
    { key: 'queued', label: t('In the queue') },
    { key: 'running', label: t('Reading and summarizing') },
    { key: 'done', label: t('Report ready') },
  ] as const
  const position = status === 'queued' ? 0 : status === 'running' ? 1 : 2
  return (
    <ol aria-label={t('Progress')} className="grid gap-3 sm:grid-cols-3">
      {steps.map((step, index) => {
        const done = index < position
        const current = index === position
        return (
          <li
            key={step.key}
            aria-current={current ? 'step' : undefined}
            className={cn(
              'flex items-center gap-3 rounded-xl border p-3 text-sm transition-colors',
              current && 'border-brand/40 bg-brand-soft/50 font-medium',
              !done && !current && 'text-muted-foreground',
            )}
          >
            <span
              className={cn(
                'flex size-7 shrink-0 items-center justify-center rounded-full border',
                done && 'border-brand bg-brand text-brand-foreground',
                current && 'border-brand text-brand',
              )}
            >
              {done ? (
                <Check className="size-4" aria-hidden />
              ) : current ? (
                <Loader2 className="size-4 animate-spin" aria-hidden />
              ) : (
                <span className="text-xs tabular-nums">{index + 1}</span>
              )}
            </span>
            {step.label}
          </li>
        )
      })}
    </ol>
  )
}

/** Time since the analysis was requested, so a long wait does not look stuck. */
function Elapsed({ since }: { since: string }) {
  const { t } = useTranslation()
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])
  return (
    <span aria-hidden className="inline-flex items-center gap-1 tabular-nums">
      <Clock className="size-3.5" />
      {elapsedSince(since, now)} {t('elapsed')}
    </span>
  )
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
  useDocumentTitle(failed ? t('Analysis failed') : t('Analyzing a video'))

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
      <div className="mx-auto max-w-3xl space-y-6 px-4 py-12 sm:px-6">
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-16 w-full" />
      </div>
    )
  }

  const languageName = SUMMARY_LANGUAGE_NAMES[data.language]
  const url = watchUrl(data.youtube_id)

  return (
    <div className="mx-auto max-w-3xl px-4 py-12 sm:px-6">
      <div className="flex flex-col gap-5 sm:flex-row sm:items-center">
        <VideoThumb id={data.youtube_id} quality="hq" className="w-full shrink-0 sm:w-48" />
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold tracking-tight">
            {failed ? t('Analysis failed') : t('Analyzing your video')}
          </h1>
          <a
            href={url}
            target="_blank"
            rel="noreferrer"
            className="mt-1.5 inline-flex max-w-full items-center gap-1 truncate text-sm text-muted-foreground hover:text-foreground"
          >
            youtube.com/watch?v={data.youtube_id}
            <ExternalLink className="size-3.5 shrink-0" aria-hidden />
          </a>
          <p className="mt-1 flex items-center gap-1.5 text-sm text-muted-foreground">
            <Globe className="size-3.5" aria-hidden />
            {t('Summary in {{language}}', { language: languageName })}
          </p>
        </div>
      </div>

      <div className="mt-8 rounded-2xl border bg-card p-5 shadow-sm sm:p-6" aria-live="polite">
        {isActive(data.status) || data.status === 'done' ? (
          <div className="space-y-5">
            <Stepper status={data.status} />
            <div
              className="h-1 overflow-hidden rounded-full bg-muted"
              role="progressbar"
              aria-label={t('Analysis in progress')}
            >
              <div className="h-full w-1/3 animate-[indeterminate_1.6s_ease-in-out_infinite] rounded-full bg-brand" />
            </div>
            <p className="text-sm">
              {data.status === 'queued' ? (
                <>
                  <strong>{t('Waiting to start…')}</strong>{' '}
                  {t('Another analysis of this video, or other analyses, are finishing first.')}
                </>
              ) : (
                <strong>{t('Reading the transcript and writing the summary…')}</strong>
              )}
            </p>
            <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-muted-foreground">
              {data.created_at && <Elapsed since={data.created_at} />}
              <span>
                {t('It usually takes 10-60 seconds, up to 3 minutes for very long videos.')}{' '}
                {t('You can leave this page: the report will be in your history.')}{' '}
                <Link
                  to="/history"
                  className="font-medium text-foreground underline-offset-4 hover:underline"
                >
                  {t('Open the history')}
                </Link>
              </span>
            </p>
          </div>
        ) : (
          <div role="alert" className="space-y-5">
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
        )}
      </div>
    </div>
  )
}
