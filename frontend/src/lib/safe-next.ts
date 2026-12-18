/** Only paths of this site: `next=https://evil.example` must not redirect away
 * (same rule as the old server-side `safe_next`). */
export function safeNext(value: string | null | undefined): string {
  if (value && value.startsWith('/') && !value.startsWith('//') && !value.includes('\\'))
    return value
  return '/'
}
