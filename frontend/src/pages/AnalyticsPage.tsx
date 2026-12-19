/**
 * Analytics (TODO item 5): what the user's analyses did and cost, from the analysis
 * log. Only their own numbers: the period is in the URL (?period=7|30|90|all) and the
 * days are counted in the browser's time zone.
 */
import type { TFunction } from 'i18next'
import {
  ChartColumn,
  CircleCheck,
  Clock,
  Coins,
  Info,
  PiggyBank,
  Play,
  TriangleAlert,
} from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import type { Analytics } from '@/api/client'
import { type AnalyticsPeriod, useAnalytics } from '@/api/queries'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { useDocumentTitle } from '@/hooks/use-document-title'
import { formatDate, formatTimestamp } from '@/lib/format'
import { SUMMARY_LANGUAGE_NAMES } from '@/i18n/report'
import { cn } from '@/lib/utils'

const PERIODS: AnalyticsPeriod[] = ['7', '30', '90', 'all']
/** Past this many days the chart shows months, not days: the bars stay readable. */
const MAX_DAY_BARS = 92
const PLOT_HEIGHT = 176 // px

type Day = Analytics['per_day'][number]
type Bucket = { label: string; long: string; done: number; cached: number; error: number }

export default function AnalyticsPage() {
  const { t, i18n } = useTranslation()
  const [params, setParams] = useSearchParams()
  const raw = params.get('period')
  const period: AnalyticsPeriod = PERIODS.includes(raw as AnalyticsPeriod)
    ? (raw as AnalyticsPeriod)
    : '30'
  const query = useAnalytics(period)
  useDocumentTitle(t('Analytics'))
  const data = query.data
  const lang = i18n.language

  const periodLabel = (p: AnalyticsPeriod) =>
    p === 'all' ? t('All') : t('{{n}} days', { n: Number(p) })

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">{t('Analytics')}</h1>
          <p className="mt-1 text-muted-foreground">
            {t('Your analyses, what they cost and what the cache saved you.')}
          </p>
        </div>
        <ToggleGroup
          type="single"
          variant="outline"
          size="sm"
          spacing={0}
          value={period}
          onValueChange={(value) => {
            if (value) setParams(value === '30' ? {} : { period: value }, { replace: true })
          }}
          aria-label={t('Period')}
        >
          {PERIODS.map((p) => (
            <ToggleGroupItem
              key={p}
              value={p}
              className="px-3 data-[state=on]:bg-brand-soft data-[state=on]:font-medium data-[state=on]:text-brand"
            >
              {periodLabel(p)}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </div>

      {data && !data.log_enabled && (
        <Alert className="mt-6">
          <Info />
          <AlertTitle>{t('The analysis log is off')}</AlertTitle>
          <AlertDescription>
            {t('New analyses are not counted until the server turns it back on (LLM_LOG).')}
          </AlertDescription>
        </Alert>
      )}

      <div aria-live="polite" aria-busy={query.isFetching} className="mt-8">
        {query.isPending ? (
          <Loading />
        ) : query.isError || !data ? (
          <Alert variant="destructive">
            <TriangleAlert />
            <AlertTitle>{t('The analytics could not be loaded.')}</AlertTitle>
            <AlertDescription>
              <Button variant="outline" size="sm" onClick={() => void query.refetch()}>
                {t('Try again')}
              </Button>
            </AlertDescription>
          </Alert>
        ) : data.first_run_at === null ? (
          <div className="flex flex-col items-center rounded-2xl border border-dashed px-6 py-16 text-center">
            <span className="flex size-12 items-center justify-center rounded-full bg-muted text-muted-foreground [&_svg]:size-6">
              <ChartColumn />
            </span>
            <p className="mt-4 font-medium">{t('No analyses yet')}</p>
            <p className="mt-1 max-w-sm text-sm text-muted-foreground">
              {t('Analyze a video: its time and cost show up here.')}
            </p>
            <Button asChild className="mt-5">
              <Link to="/">{t('Analyze your first video')}</Link>
            </Button>
          </div>
        ) : (
          <div
            className={cn('space-y-6 transition-opacity', query.isPlaceholderData && 'opacity-60')}
          >
            <Tiles data={data} lang={lang} />
            <PerDay data={data} lang={lang} />
            <div className="grid gap-6 md:grid-cols-2">
              <Panel
                title={t('Why analyses failed')}
                note={
                  data.failed
                    ? data.failed === 1
                      ? t('1 failed analysis')
                      : t('{{n}} failed analyses', { n: data.failed })
                    : undefined
                }
              >
                {data.failures.length ? (
                  <Ranked items={data.failures.map((f) => [errorLabel(t, f.key), f.count])} />
                ) : (
                  <p className="flex items-center gap-2 text-sm text-muted-foreground">
                    <CircleCheck className="size-4 text-success" aria-hidden />
                    {t('No failed analyses in this period.')}
                  </p>
                )}
              </Panel>
              <Panel title={t('Summary languages')}>
                {data.languages.length ? (
                  <Ranked
                    items={data.languages.map((l) => [
                      SUMMARY_LANGUAGE_NAMES[l.key as keyof typeof SUMMARY_LANGUAGE_NAMES] ??
                        l.key.toUpperCase(),
                      l.count,
                    ])}
                  />
                ) : (
                  <p className="text-sm text-muted-foreground">{t('No reports in this period.')}</p>
                )}
              </Panel>
            </div>
            <p className="flex gap-2 text-xs text-muted-foreground">
              <Info className="mt-px size-3.5 shrink-0" aria-hidden />
              <span>
                {t(
                  'Costs are those of the AI model, retries and failures included; reports from the cache cost nothing. Counted since your first logged analysis, {{date}}.',
                  { date: formatDate(data.first_run_at, lang, false) },
                )}
              </span>
            </p>
          </div>
        )}
      </div>
    </div>
  )
}

// --- Numbers ------------------------------------------------------------------------

function usd(value: number, lang: string): string {
  const digits = value === 0 || value >= 1 ? 2 : value >= 0.01 ? 3 : 4
  return new Intl.NumberFormat(lang, {
    style: 'currency',
    currency: 'USD',
    currencyDisplay: 'narrowSymbol',
    minimumFractionDigits: 2,
    maximumFractionDigits: digits,
  }).format(value)
}

function compact(value: number, lang: string): string {
  return new Intl.NumberFormat(lang, { notation: 'compact', maximumFractionDigits: 1 }).format(
    value,
  )
}

function hours(seconds: number, t: TFunction): string {
  const minutes = Math.round(seconds / 60)
  if (seconds > 0 && minutes === 0) return t('< 1 min')
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  return h ? t('{{h}} h {{m}} min', { h, m }) : t('{{m}} min', { m })
}

/** Short names of the error codes (the API's messages are sentences). */
function errorLabel(t: TFunction, code: string): string {
  switch (code) {
    case 'invalid_url':
      return t('Invalid link')
    case 'unsupported_url':
      return t('Link not supported')
    case 'video_not_found':
      return t('Video not found')
    case 'video_unplayable':
      return t('Video not playable')
    case 'age_restricted':
      return t('Age-restricted video')
    case 'video_too_long':
      return t('Video too long')
    case 'no_transcript':
      return t('No transcript')
    case 'youtube_blocked':
      return t('Blocked by YouTube')
    case 'youtube_unavailable':
      return t('YouTube unavailable')
    case 'summary_failed':
      return t('Summary failed')
    case 'daily_limit':
      return t('Daily limit reached')
    case 'job_interrupted':
      return t('Interrupted by a restart')
    case 'internal_error':
      return t('Unexpected error')
    default:
      return code
  }
}

// --- Tiles --------------------------------------------------------------------------

function Tiles({ data, lang }: { data: Analytics; lang: string }) {
  const { t } = useTranslation()
  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Tile
          icon={<Play />}
          label={t('Videos analyzed')}
          value={String(data.videos)}
          note={t('{{n}} new · {{c}} from the cache', { n: data.new, c: data.cached })}
        />
        <Tile
          icon={<Coins />}
          label={t('Spending')}
          value={usd(data.cost_usd, lang)}
          note={
            data.avg_cost_usd === null
              ? t('No new analyses')
              : t('{{cost}} per new analysis', { cost: usd(data.avg_cost_usd, lang) })
          }
        />
        <Tile
          icon={<Clock />}
          label={t('Video summarized')}
          value={hours(data.video_seconds, t)}
          note={t('Time you did not have to watch')}
        />
        <Tile
          icon={<PiggyBank />}
          label={t('Saved by the cache')}
          value={usd(data.saved_usd, lang)}
          note={
            data.cached === 1
              ? t('1 report at no cost')
              : t('{{n}} reports at no cost', { n: data.cached })
          }
        />
      </div>
      <dl className="grid grid-cols-1 divide-y rounded-xl border bg-card text-sm sm:grid-cols-3 sm:divide-x sm:divide-y-0">
        <Detail
          label={t('Average time of a new analysis')}
          value={
            data.avg_seconds === null
              ? '—'
              : data.avg_seconds < 60
                ? `${Math.round(data.avg_seconds)} s`
                : formatTimestamp(data.avg_seconds)
          }
        />
        <Detail label={t('Tokens read')} value={compact(data.input_tokens, lang)} />
        <Detail label={t('Tokens written')} value={compact(data.output_tokens, lang)} />
      </dl>
    </>
  )
}

function Tile({
  icon,
  label,
  value,
  note,
}: {
  icon: ReactNode
  label: string
  value: string
  note: string
}) {
  return (
    <div className="rounded-xl border bg-card p-5 shadow-xs">
      <div className="flex items-center gap-2 text-sm text-muted-foreground">
        <span className="text-brand [&_svg]:size-4" aria-hidden>
          {icon}
        </span>
        {label}
      </div>
      <p className="mt-3 text-3xl font-semibold tracking-tight tabular-nums">{value}</p>
      <p className="mt-1 text-xs text-muted-foreground">{note}</p>
    </div>
  )
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3 px-5 py-3 sm:block">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="font-medium tabular-nums sm:mt-1">{value}</dd>
    </div>
  )
}

// --- Analyses per day ---------------------------------------------------------------

function buckets(days: Day[], lang: string): Bucket[] {
  const local = (iso: string) => {
    const [y, m, d] = iso.split('-').map(Number)
    return new Date(y, m - 1, d)
  }
  if (days.length <= MAX_DAY_BARS) {
    const short = new Intl.DateTimeFormat(lang, { day: 'numeric', month: 'short' })
    const long = new Intl.DateTimeFormat(lang, { weekday: 'short', day: 'numeric', month: 'long' })
    return days.map((d) => ({
      label: short.format(local(d.date)),
      long: long.format(local(d.date)),
      done: d.done,
      cached: d.cached,
      error: d.error,
    }))
  }
  const month = new Intl.DateTimeFormat(lang, { month: 'short', year: 'numeric' })
  const longMonth = new Intl.DateTimeFormat(lang, { month: 'long', year: 'numeric' })
  const out = new Map<string, Bucket>()
  for (const d of days) {
    const key = d.date.slice(0, 7)
    const b = out.get(key) ?? {
      label: month.format(local(d.date)),
      long: longMonth.format(local(d.date)),
      done: 0,
      cached: 0,
      error: 0,
    }
    b.done += d.done
    b.cached += d.cached
    b.error += d.error
    out.set(key, b)
  }
  return [...out.values()]
}

/** A round top for the axis: 4 lines at 1, 2, 5 × 10ⁿ steps. */
function niceTop(max: number): number {
  if (max <= 4) return 4
  const raw = max / 4
  const power = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 5, 10].map((f) => f * power).find((s) => s >= raw) ?? raw
  return step * 4
}

function PerDay({ data, lang }: { data: Analytics; lang: string }) {
  const { t } = useTranslation()
  const bars = buckets(data.per_day, lang)
  const byMonth = data.per_day.length > MAX_DAY_BARS
  const top = niceTop(Math.max(0, ...bars.map((b) => b.done + b.cached + b.error)))
  const ticks = [4, 3, 2, 1, 0].map((i) => (top / 4) * i)
  const empty = data.new + data.cached + data.failed === 0
  const series = [
    { key: 'done', label: t('New'), color: 'bg-series-new' },
    { key: 'cached', label: t('From the cache'), color: 'bg-series-cached' },
    { key: 'error', label: t('Failed'), color: 'bg-series-failed' },
  ] as const
  const tooltip = (b: Bucket) =>
    `${b.long}: ${t('{{n}} new', { n: b.done })}, ${t('{{n}} from the cache', { n: b.cached })}, ${t('{{n}} failed', { n: b.error })}`

  return (
    <Panel
      title={byMonth ? t('Analyses per month') : t('Analyses per day')}
      note={
        <ul className="flex flex-wrap gap-x-4 gap-y-1" aria-label={t('Legend')}>
          {series.map((s) => (
            <li key={s.key} className="flex items-center gap-1.5">
              <span className={cn('size-2.5 rounded-[3px]', s.color)} aria-hidden />
              {s.label}
            </li>
          ))}
        </ul>
      }
    >
      <div className="relative flex gap-3">
        {/* y axis */}
        <div
          className="flex shrink-0 flex-col justify-between text-right text-[11px] text-muted-foreground tabular-nums"
          style={{ height: PLOT_HEIGHT }}
          aria-hidden
        >
          {ticks.map((v) => (
            <span key={v} className="-my-1.5 leading-3">
              {v}
            </span>
          ))}
        </div>
        <div className="relative min-w-0 flex-1">
          {/* hairline grid */}
          <div
            className="pointer-events-none absolute inset-x-0 top-0 flex flex-col justify-between"
            style={{ height: PLOT_HEIGHT }}
            aria-hidden
          >
            {ticks.map((v) => (
              <div
                key={v}
                className={cn('border-t', v === 0 ? 'border-border' : 'border-border/50')}
              />
            ))}
          </div>
          {empty && (
            <p
              className="absolute inset-x-0 top-0 flex items-center justify-center text-sm text-muted-foreground"
              style={{ height: PLOT_HEIGHT }}
            >
              {t('No analyses in this period.')}
            </p>
          )}
          <ol
            className="relative flex items-end gap-0.5"
            style={{ height: PLOT_HEIGHT }}
            aria-label={byMonth ? t('Analyses per month') : t('Analyses per day')}
          >
            {bars.map((b, i) => {
              const total = b.done + b.cached + b.error
              return (
                <li key={i} className="flex h-full min-w-0 flex-1 justify-center">
                  <Tooltip>
                    <TooltipTrigger asChild>
                      {/* The whole column is the target: bigger than the bar. */}
                      <div
                        tabIndex={0}
                        aria-label={tooltip(b)}
                        className="group flex h-full w-full max-w-6 flex-col-reverse items-stretch rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        {total > 0 && (
                          <div
                            className="flex flex-col-reverse gap-0.5 overflow-hidden rounded-t-[4px] transition-opacity group-hover:opacity-80"
                            style={{ height: (total / top) * PLOT_HEIGHT }}
                          >
                            {series.map((s) =>
                              b[s.key] ? (
                                <div
                                  key={s.key}
                                  className={cn('min-h-0.5', s.color)}
                                  style={{ flexGrow: b[s.key], flexBasis: 0 }}
                                />
                              ) : null,
                            )}
                          </div>
                        )}
                      </div>
                    </TooltipTrigger>
                    <TooltipContent side="top" className="text-xs">
                      <div className="space-y-0.5">
                        <p className="font-medium">{b.long}</p>
                        {series.map((s) => (
                          <p key={s.key} className="flex items-center gap-1.5 tabular-nums">
                            <span className={cn('size-2 rounded-[2px]', s.color)} aria-hidden />
                            {s.label}: {b[s.key]}
                          </p>
                        ))}
                      </div>
                    </TooltipContent>
                  </Tooltip>
                </li>
              )
            })}
          </ol>
          {bars.length > 0 && (
            <div
              className="mt-2 flex justify-between text-[11px] text-muted-foreground"
              aria-hidden
            >
              <span>{bars[0].label}</span>
              {bars.length > 2 && <span>{bars[Math.floor((bars.length - 1) / 2)].label}</span>}
              <span>{bars[bars.length - 1].label}</span>
            </div>
          )}
        </div>
      </div>
      {!empty && (
        <details className="mt-4 text-sm">
          <summary className="w-fit cursor-pointer text-muted-foreground hover:text-foreground">
            {t('Show as a table')}
          </summary>
          <div className="mt-3 max-h-72 overflow-auto rounded-lg border">
            <table className="w-full text-left tabular-nums">
              <thead className="sticky top-0 bg-muted text-xs text-muted-foreground">
                <tr>
                  <th className="px-3 py-2 font-medium">{byMonth ? t('Month') : t('Day')}</th>
                  {series.map((s) => (
                    <th key={s.key} className="px-3 py-2 text-right font-medium">
                      {s.label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {bars
                  .filter((b) => b.done + b.cached + b.error > 0)
                  .reverse()
                  .map((b, i) => (
                    <tr key={i} className="border-t">
                      <td className="px-3 py-1.5">{b.long}</td>
                      <td className="px-3 py-1.5 text-right">{b.done}</td>
                      <td className="px-3 py-1.5 text-right">{b.cached}</td>
                      <td className="px-3 py-1.5 text-right">{b.error}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </Panel>
  )
}

// --- Ranked bars --------------------------------------------------------------------

function Ranked({ items }: { items: [string, number][] }) {
  const max = Math.max(1, ...items.map(([, n]) => n))
  return (
    <ul className="space-y-3">
      {items.map(([label, n]) => (
        <li
          key={label}
          className="grid grid-cols-[minmax(0,10rem)_1fr_auto] items-center gap-3 text-sm"
        >
          <span className="truncate" title={label}>
            {label}
          </span>
          <span className="h-3 rounded-r-[4px] bg-muted/60">
            <span
              className="block h-full rounded-r-[4px] bg-chart-1"
              style={{ width: `${(n / max) * 100}%` }}
            />
          </span>
          <span className="w-6 text-right font-medium tabular-nums">{n}</span>
        </li>
      ))}
    </ul>
  )
}

// --- Layout -------------------------------------------------------------------------

function Panel({
  title,
  note,
  children,
}: {
  title: string
  note?: ReactNode
  children: ReactNode
}) {
  return (
    <section className="rounded-xl border bg-card p-5 shadow-xs" aria-label={title}>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <h2 className="font-medium">{title}</h2>
        {note && <div className="text-xs text-muted-foreground">{note}</div>}
      </div>
      {children}
    </section>
  )
}

function Loading() {
  return (
    <div className="space-y-6" aria-hidden>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-32 rounded-xl" />
        ))}
      </div>
      <Skeleton className="h-16 rounded-xl" />
      <Skeleton className="h-72 rounded-xl" />
    </div>
  )
}
