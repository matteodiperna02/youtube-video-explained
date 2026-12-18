import { History, Plus, Search, SearchX } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import { useHistory } from '@/api/queries'
import { VideoCard } from '@/components/VideoCard'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { useDebounced } from '@/hooks/use-debounced'
import { useDocumentTitle } from '@/hooks/use-document-title'

export const SEARCH_DELAY_MS = 300

export default function HistoryPage() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const [q, setQ] = useState(params.get('q') ?? '')
  const search = useDebounced(q.trim().slice(0, 200), SEARCH_DELAY_MS)
  const history = useHistory(search, 100)
  useDocumentTitle(t('History'))

  // The search is part of the URL: it survives a reload and can be shared or bookmarked.
  useEffect(() => {
    if ((params.get('q') ?? '') !== search) {
      setParams(search ? { q: search } : {}, { replace: true })
    }
  }, [search, params, setParams])

  const items = history.data ?? []

  return (
    <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-3xl font-semibold tracking-tight">{t('Your videos')}</h1>
        <Button asChild size="sm">
          <Link to="/">
            <Plus />
            {t('Analyze a video')}
          </Link>
        </Button>
      </div>

      <form role="search" onSubmit={(e) => e.preventDefault()} className="relative mt-6">
        <Search
          className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
          aria-hidden
        />
        <Input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder={t('Search by title')}
          aria-label={t('Search by title')}
          autoComplete="off"
          maxLength={200}
          className="h-11 pl-9"
        />
      </form>

      <div aria-live="polite" aria-busy={history.isFetching} className="mt-6">
        {history.isPending ? (
          <div className="space-y-3" aria-hidden>
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-24 w-full rounded-xl" />
            ))}
          </div>
        ) : items.length > 0 ? (
          <>
            <p className="mb-3 text-sm text-muted-foreground">
              {items.length === 1 ? t('1 video') : t('{{n}} videos', { n: items.length })}
              {search && <> {t('matching “{{q}}”', { q: search })}</>}.
            </p>
            <ul className="space-y-3">
              {items.map((item) => (
                <li key={item.report_id}>
                  <VideoCard item={item} />
                </li>
              ))}
            </ul>
          </>
        ) : search ? (
          <Empty icon={<SearchX />} text={t('No videos match “{{q}}”.', { q: search })}>
            <Button variant="outline" onClick={() => setQ('')}>
              {t('Show all')}
            </Button>
          </Empty>
        ) : (
          <Empty icon={<History />} text={t('You have not analyzed any video yet.')}>
            <Button asChild>
              <Link to="/">{t('Analyze your first video')}</Link>
            </Button>
          </Empty>
        )}
      </div>
    </div>
  )
}

function Empty({
  icon,
  text,
  children,
}: {
  icon: React.ReactNode
  text: string
  children: React.ReactNode
}) {
  return (
    <div className="flex flex-col items-center rounded-2xl border border-dashed px-6 py-16 text-center">
      <span className="flex size-12 items-center justify-center rounded-full bg-muted text-muted-foreground [&_svg]:size-6">
        {icon}
      </span>
      <p className="mt-4 text-muted-foreground">{text}</p>
      <div className="mt-5">{children}</div>
    </div>
  )
}
