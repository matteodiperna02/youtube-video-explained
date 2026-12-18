import { ArrowRight, Clock, FileText, Link2, Play, Sparkles } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useLimits } from '@/api/queries'
import { Button } from '@/components/ui/button'
import { useDocumentTitle } from '@/hooks/use-document-title'

/** A static picture of a report: visitors see what they get before signing up. */
function ReportPreview() {
  const { t } = useTranslation()
  const sections: [string, string][] = [
    ['0:00', t('Two lines of defence')],
    ['4:15', t('What a memory cell is')],
    ['11:30', t('Why vaccines work')],
  ]
  return (
    <figure className="relative">
      <div
        aria-hidden
        className="absolute -inset-6 -z-10 rounded-[2rem] bg-gradient-to-br from-brand/20 via-brand/5 to-transparent blur-2xl"
      />
      <div
        role="img"
        aria-label={t('Example of a report: a short summary and three sections with timestamps')}
        className="rounded-2xl border bg-card p-5 shadow-xl shadow-brand/5"
      >
        <div className="flex aspect-video items-center justify-center rounded-xl bg-gradient-to-br from-brand to-brand/70">
          <span className="flex size-12 items-center justify-center rounded-full bg-white/90 text-brand shadow">
            <Play className="size-5 translate-x-px fill-current" />
          </span>
        </div>
        <p className="mt-4 font-semibold">{t('How the immune system remembers')}</p>
        <p className="text-sm text-muted-foreground">{t('Science channel')} · 18:42</p>
        <p className="mt-4 text-xs font-medium tracking-wide text-muted-foreground uppercase">
          {t('Summary')}
        </p>
        <p className="mt-1 text-sm leading-relaxed">
          {t(
            'Memory cells keep a record of past infections, so the body answers faster the second time.',
          )}
        </p>
        <p className="mt-4 text-xs font-medium tracking-wide text-muted-foreground uppercase">
          {t('Sections')}
        </p>
        <ul className="mt-2 space-y-1.5 text-sm">
          {sections.map(([ts, title]) => (
            <li key={ts} className="flex items-center gap-2">
              <span className="rounded-md bg-brand-soft px-1.5 py-0.5 font-mono text-xs text-brand tabular-nums">
                {ts}
              </span>
              {title}
            </li>
          ))}
        </ul>
      </div>
      <figcaption className="mt-3 text-center text-xs text-muted-foreground">
        {t('Every timestamp starts the video at that point.')}
      </figcaption>
    </figure>
  )
}

export default function LandingPage() {
  const { t } = useTranslation()
  const limits = useLimits()
  useDocumentTitle(t('Understand a YouTube video in a minute'))

  const steps = [
    {
      icon: Link2,
      title: t('Paste a link'),
      text: t('Any YouTube video with subtitles, up to 3 hours long.'),
    },
    {
      icon: Clock,
      title: t('Wait a few seconds'),
      text: t(
        'The app reads the transcript and writes the summary, usually in less than a minute.',
      ),
    },
    {
      icon: FileText,
      title: t('Read and keep it'),
      text: t(
        'Jump to any part of the video from the summary. Every report stays in your history.',
      ),
    },
  ]

  return (
    <div className="overflow-hidden">
      <section className="mx-auto grid max-w-6xl items-center gap-12 px-4 py-16 sm:px-6 md:py-24 lg:grid-cols-[1.1fr_1fr]">
        <div>
          <p className="inline-flex items-center gap-1.5 rounded-full border bg-brand-soft/60 px-3 py-1 text-xs font-medium text-brand">
            <Sparkles className="size-3.5" aria-hidden />
            {t('AI summaries of YouTube videos')}
          </p>
          <h1 className="mt-5 text-4xl font-semibold tracking-tight sm:text-5xl lg:text-6xl">
            {t('Understand a YouTube video in a minute')}
          </h1>
          <p className="mt-5 max-w-xl text-lg leading-relaxed text-muted-foreground">
            {t(
              'Paste a link and get a clear report: an overview, the key points, sections with clickable timestamps and the conclusions, in Italian or English.',
            )}
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Button asChild size="lg">
              <Link to="/register">
                {t('Create a free account')}
                <ArrowRight />
              </Link>
            </Button>
            <Button asChild size="lg" variant="outline">
              <Link to="/login">{t('Log in')}</Link>
            </Button>
          </div>
          {limits.data && (
            <p className="mt-4 text-sm text-muted-foreground">
              {t('Up to {{limit}} new videos a day. You only need an email and a password.', {
                limit: limits.data.daily_limit,
              })}
            </p>
          )}
        </div>
        <ReportPreview />
      </section>

      <section aria-labelledby="how-title" className="border-y bg-muted/30">
        <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
          <h2 id="how-title" className="text-center text-2xl font-semibold tracking-tight">
            {t('How it works')}
          </h2>
          <ol className="mt-10 grid gap-6 md:grid-cols-3">
            {steps.map(({ icon: Icon, title, text }, index) => (
              <li key={title} className="rounded-2xl border bg-card p-6">
                <div className="flex items-center gap-3">
                  <span className="flex size-10 items-center justify-center rounded-xl bg-brand-soft text-brand">
                    <Icon className="size-5" aria-hidden />
                  </span>
                  <span className="text-sm font-medium text-muted-foreground tabular-nums">
                    0{index + 1}
                  </span>
                </div>
                <h3 className="mt-4 font-semibold">{title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-4 py-20 text-center sm:px-6">
        <h2 className="text-3xl font-semibold tracking-tight">{t('Ready to save time?')}</h2>
        <Button asChild size="lg" className="mt-6">
          <Link to="/register">
            {t('Create a free account')}
            <ArrowRight />
          </Link>
        </Button>
      </section>
    </div>
  )
}
