import { ArrowRight, CircleCheck, Link2, Loader2 } from 'lucide-react'
import { type FormEvent, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useSearchParams } from 'react-router'

import { ApiError } from '@/api/client'
import { RECENT_LIMIT, useAnalyze, useHistory, useQuota } from '@/api/queries'
import { VideoCard } from '@/components/VideoCard'
import { FieldError, Segmented } from '@/components/forms'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { useDocumentTitle } from '@/hooks/use-document-title'
import { SUMMARY_LANGUAGE_NAMES, type SummaryLanguage } from '@/i18n/report'
import { usePreferences } from '@/lib/preferences'
import { cn } from '@/lib/utils'
import { parseVideoUrl, thumbnailUrl } from '@/lib/youtube'

function Quota() {
  const { t } = useTranslation()
  const quota = useQuota()
  if (!quota.data) return <Skeleton className="h-10 w-full" />
  const { remaining_today: remaining, daily_limit: limit } = quota.data
  const share = limit > 0 ? remaining / limit : 0
  return (
    <div id="quota" className="flex items-start gap-3 text-sm text-muted-foreground">
      <div aria-hidden className="mt-1.5 h-1.5 w-16 shrink-0 overflow-hidden rounded-full bg-muted">
        <div
          className={cn('h-full rounded-full', share <= 0.2 ? 'bg-warning' : 'bg-brand')}
          style={{ width: `${Math.max(0, Math.min(1, share)) * 100}%` }}
        />
      </div>
      <p>
        {remaining > 0
          ? t('{{remaining}} of {{limit}} new analyses left in the next 24 hours.', {
              remaining,
              limit,
            })
          : t('You used your {{limit}} new analyses for the last 24 hours.', { limit })}{' '}
        {t('Videos already analyzed by anyone open at once and do not count.')}
      </p>
    </div>
  )
}

function RecentVideos() {
  const { t } = useTranslation()
  const recent = useHistory('', RECENT_LIMIT)
  const items = recent.data?.slice(0, 4) ?? []
  if (!items.length) return null
  return (
    <section aria-labelledby="recent-title" className="mt-14">
      <div className="mb-4 flex items-baseline justify-between gap-4">
        <h2 id="recent-title" className="text-lg font-semibold tracking-tight">
          {t('Recent videos')}
        </h2>
        <Link
          to="/history"
          className="flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
        >
          {t('All your videos')}
          <ArrowRight className="size-3.5" aria-hidden />
        </Link>
      </div>
      <ul className="grid gap-4 sm:grid-cols-2">
        {items.map((item) => (
          <li key={item.report_id}>
            <VideoCard item={item} layout="grid" />
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function HomePage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const { language: uiLanguage } = usePreferences()
  const quota = useQuota()
  const analyze = useAnalyze()
  const [url, setUrl] = useState(params.get('url') ?? '')
  const [language, setLanguage] = useState<SummaryLanguage>(
    params.get('language') === 'en' || params.get('language') === 'it'
      ? (params.get('language') as SummaryLanguage)
      : uiLanguage,
  )
  const [error, setError] = useState<string | null>(null)
  useDocumentTitle(t('Analyze a video'))

  const parsed = useMemo(() => (url.trim() ? parseVideoUrl(url) : null), [url])
  const recognized = parsed?.ok ? parsed.id : null
  const noQuota = quota.data ? quota.data.remaining_today <= 0 : false
  const maxHours = quota.data ? Math.floor(quota.data.max_video_seconds / 3600) : 3

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!url.trim()) {
      setError(t('Paste the link of a YouTube video.'))
      return
    }
    setError(null)
    analyze.mutate(
      { url: url.trim(), language },
      {
        onSuccess: (result) => {
          if (result.from_cache && result.report_id) navigate(`/reports/${result.report_id}`)
          else if (result.job_id) navigate(`/jobs/${result.job_id}`)
        },
        onError: (e) =>
          setError(e instanceof ApiError ? e.message : t('The analysis did not succeed.')),
      },
    )
  }

  return (
    <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6 md:py-14">
      {params.get('welcome') && (
        <Alert className="mb-8 border-brand/30 bg-brand-soft/50">
          <CircleCheck className="text-brand" />
          <AlertDescription className="text-foreground">
            {t(
              'Your account is ready. Paste the link of a YouTube video below to get your first report.',
            )}
          </AlertDescription>
        </Alert>
      )}

      <section aria-labelledby="analyze-title">
        <h1 id="analyze-title" className="text-3xl font-semibold tracking-tight sm:text-4xl">
          {t('Analyze a video')}
        </h1>
        <p className="mt-2 text-muted-foreground">
          {t(
            'Paste a YouTube link: you get an overview, key points, sections with timestamps and conclusions.',
          )}
        </p>

        <form
          onSubmit={submit}
          noValidate
          className="mt-8 space-y-6 rounded-2xl border bg-card p-5 shadow-sm sm:p-6"
        >
          <div className="grid gap-2">
            <Label htmlFor="url">{t('YouTube link')}</Label>
            <div className="flex flex-col gap-2 sm:flex-row">
              <div className="relative flex-1">
                <Link2
                  className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
                  aria-hidden
                />
                <Input
                  id="url"
                  name="url"
                  type="text"
                  inputMode="url"
                  autoComplete="off"
                  spellCheck={false}
                  autoFocus
                  placeholder="https://www.youtube.com/watch?v=…"
                  value={url}
                  onChange={(e) => {
                    setUrl(e.target.value)
                    setError(null)
                  }}
                  aria-invalid={error ? true : undefined}
                  aria-describedby={error ? 'url-error' : 'url-help'}
                  className="h-11 pl-9 text-base"
                />
              </div>
              <Button
                type="submit"
                size="lg"
                disabled={analyze.isPending}
                aria-describedby={noQuota ? 'quota' : undefined}
              >
                {analyze.isPending && <Loader2 className="animate-spin" />}
                {t('Analyze')}
              </Button>
            </div>
            {error ? (
              <FieldError id="url-error">{error}</FieldError>
            ) : (
              <p id="url-help" className="text-xs text-muted-foreground">
                {t(
                  'Links from youtube.com, youtu.be, Shorts and live videos that have ended. Up to {{hours}} hours.',
                  { hours: maxHours },
                )}
              </p>
            )}
            <div aria-live="polite">
              {recognized && (
                <div className="mt-2 flex items-center gap-3 rounded-xl border bg-muted/40 p-2 pr-4 animate-in fade-in-0">
                  <img
                    src={thumbnailUrl(recognized, 'mq')}
                    alt=""
                    className="aspect-video w-24 rounded-md object-cover"
                  />
                  <p className="text-sm">
                    {t('YouTube video recognized. Choose the language and press Analyze.')}
                  </p>
                </div>
              )}
            </div>
          </div>

          <Segmented
            legend={t('Summary language')}
            name="language"
            value={language}
            onChange={setLanguage}
            options={(Object.keys(SUMMARY_LANGUAGE_NAMES) as SummaryLanguage[]).map((code) => ({
              value: code,
              label: SUMMARY_LANGUAGE_NAMES[code],
              lang: code,
            }))}
          />

          <Quota />
        </form>
      </section>

      <RecentVideos />
    </div>
  )
}
