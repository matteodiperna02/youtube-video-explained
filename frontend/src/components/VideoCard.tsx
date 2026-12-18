import { ChevronRight } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import type { HistoryItem } from '@/api/client'
import { VideoThumb } from '@/components/VideoThumb'
import { Badge } from '@/components/ui/badge'
import { formatDate, formatTimestamp } from '@/lib/format'
import { usePreferences } from '@/lib/preferences'
import { cn } from '@/lib/utils'

/** One analyzed video: thumbnail with its length, title, channel, language, date. */
export function VideoCard({
  item,
  layout = 'row',
}: {
  item: HistoryItem
  layout?: 'row' | 'grid'
}) {
  const { t } = useTranslation()
  const { language } = usePreferences()
  const title = item.title || item.youtube_id
  return (
    <Link
      to={`/reports/${item.report_id}`}
      className={cn(
        'group flex gap-4 rounded-xl border bg-card p-3 transition-colors outline-none hover:border-brand/40 hover:bg-accent/40 focus-visible:ring-3 focus-visible:ring-ring/50',
        layout === 'grid' ? 'flex-col' : 'items-center',
      )}
    >
      <div className={cn('relative shrink-0', layout === 'grid' ? 'w-full' : 'w-32 sm:w-40')}>
        <VideoThumb id={item.youtube_id} src={item.thumbnail_url} />
        {item.duration_seconds ? (
          <span className="absolute right-1.5 bottom-1.5 rounded bg-black/75 px-1.5 py-0.5 text-[0.7rem] font-medium text-white tabular-nums">
            {formatTimestamp(item.duration_seconds)}
          </span>
        ) : null}
      </div>
      <div className="min-w-0 flex-1">
        <p className="line-clamp-2 font-medium leading-snug group-hover:text-foreground">{title}</p>
        <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
          {item.channel && <span className="truncate">{item.channel}</span>}
          <Badge variant="secondary" className="uppercase" title={t('Summary language')}>
            {item.language}
          </Badge>
          <time dateTime={item.requested_at}>{formatDate(item.requested_at, language)}</time>
        </div>
      </div>
      {layout === 'row' && (
        <ChevronRight
          className="size-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5"
          aria-hidden
        />
      )}
    </Link>
  )
}
