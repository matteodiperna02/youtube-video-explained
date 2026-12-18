/**
 * YouTube video id from a link, with the same rules as the backend
 * (backend/app/utils/youtube.py `parse_video_url`). Used only to show a preview while
 * the user types: the backend checks the link again and has the last word.
 */
const VIDEO_ID_RE = /^[0-9A-Za-z_-]{11}$/
const YOUTUBE_HOSTS = new Set([
  'youtube.com',
  'www.youtube.com',
  'm.youtube.com',
  'music.youtube.com',
  'youtube-nocookie.com',
  'www.youtube-nocookie.com',
])
const SHORT_HOSTS = new Set(['youtu.be', 'www.youtu.be'])
const PATH_PREFIXES = new Set(['shorts', 'live', 'embed', 'v'])

export type ParsedLink =
  { ok: true; id: string } | { ok: false; reason: 'invalid_url' | 'unsupported_url' }

export function parseVideoUrl(input: string): ParsedLink {
  let text = (input ?? '').trim()
  if (VIDEO_ID_RE.test(text)) return { ok: true, id: text }
  if (!text.includes('://')) text = `https://${text}`
  let url: URL
  try {
    url = new URL(text)
  } catch {
    return { ok: false, reason: 'invalid_url' }
  }
  const host = url.hostname.toLowerCase()
  const parts = url.pathname.split('/').filter(Boolean)
  let candidate = ''
  if (SHORT_HOSTS.has(host)) {
    candidate = parts[0] ?? ''
  } else if (YOUTUBE_HOSTS.has(host)) {
    if (parts[0] === 'watch') candidate = url.searchParams.get('v') ?? ''
    else if (parts.length >= 2 && PATH_PREFIXES.has(parts[0])) candidate = parts[1]
    else if (
      parts.length > 0 &&
      (parts[0] === 'playlist' ||
        parts[0].startsWith('@') ||
        ['channel', 'c', 'user'].includes(parts[0]))
    )
      return { ok: false, reason: 'unsupported_url' }
  } else {
    return { ok: false, reason: 'invalid_url' }
  }
  return VIDEO_ID_RE.test(candidate)
    ? { ok: true, id: candidate }
    : { ok: false, reason: 'invalid_url' }
}

export const thumbnailUrl = (id: string, quality: 'mq' | 'hq' = 'hq') =>
  `https://i.ytimg.com/vi/${id}/${quality}default.jpg`

export const watchUrl = (id: string, start?: number) =>
  `https://www.youtube.com/watch?v=${id}${start ? `&t=${start}s` : ''}`
