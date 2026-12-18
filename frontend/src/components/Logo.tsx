import { cn } from '@/lib/utils'

/** The brand mark (same drawing as the favicon): lines of text and a play triangle. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true" className={cn('size-7 shrink-0', className)}>
      <rect width="32" height="32" rx="8" className="fill-brand" />
      <path
        d="M9 10h9M9 15h14M9 20h7"
        className="stroke-brand-foreground"
        strokeWidth="2.4"
        strokeLinecap="round"
      />
      <path d="M20 18.5v5.5l4.5-2.75z" className="fill-brand-foreground" />
    </svg>
  )
}

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn('flex items-center gap-2 font-semibold tracking-tight', className)}>
      <LogoMark />
      <span className="truncate">
        YouTube video <span className="text-brand">explained</span>
      </span>
    </span>
  )
}
