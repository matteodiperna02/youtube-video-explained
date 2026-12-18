/** 0 → "0:00", 754 → "12:34", 6125 → "1:42:05" (backend `format_timestamp`). */
export function formatTimestamp(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds))
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const secs = total % 60
  const pad = (n: number) => String(n).padStart(2, '0')
  return hours ? `${hours}:${pad(minutes)}:${pad(secs)}` : `${minutes}:${pad(secs)}`
}

/** A date from the API (ISO 8601 with offset) in the browser's time zone. */
export function formatDate(iso: string, language: string, withTime = true): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat(language, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    ...(withTime ? { hour: '2-digit', minute: '2-digit' } : {}),
  }).format(date)
}

/** Elapsed time "m:ss" since an ISO date, for the job page. */
export function elapsedSince(iso: string, now: number = Date.now()): string {
  return formatTimestamp((now - new Date(iso).getTime()) / 1000)
}
