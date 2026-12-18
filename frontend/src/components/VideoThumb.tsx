import { thumbnailUrl } from '@/lib/youtube'
import { cn } from '@/lib/utils'

/** 16:9 thumbnail with reserved space, so the layout does not jump while it loads. */
export function VideoThumb({
  id,
  src,
  className,
  quality = 'mq',
}: {
  id: string
  src?: string | null
  className?: string
  quality?: 'mq' | 'hq'
}) {
  return (
    <div className={cn('relative aspect-video overflow-hidden rounded-lg bg-muted', className)}>
      <img
        src={src || thumbnailUrl(id, quality)}
        alt=""
        loading="lazy"
        decoding="async"
        className="absolute inset-0 size-full object-cover"
      />
    </div>
  )
}
