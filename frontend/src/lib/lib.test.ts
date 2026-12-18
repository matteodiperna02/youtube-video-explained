import { describe, expect, it } from 'vitest'

import { elapsedSince, formatTimestamp } from './format'
import { browserLanguage } from './preferences'
import { safeNext } from './safe-next'
import { parseVideoUrl } from './youtube'

const ID = 'dQw4w9WgXcQ'

// Same cases as backend/tests/test_utils.py (test_parse_valid_urls, test_parse_rejected_urls).
describe('parseVideoUrl', () => {
  it.each([
    `https://www.youtube.com/watch?v=${ID}`,
    `https://www.youtube.com/watch?feature=share&v=${ID}&t=42s`,
    `https://m.youtube.com/watch?v=${ID}`,
    `https://music.youtube.com/watch?v=${ID}`,
    `https://youtu.be/${ID}?si=abc`,
    `https://www.youtube.com/shorts/${ID}`,
    `https://www.youtube.com/live/${ID}`,
    `https://www.youtube.com/embed/${ID}`,
    `https://www.youtube-nocookie.com/embed/${ID}`,
    `youtube.com/watch?v=${ID}`,
    ID,
    `  ${ID}  `,
  ])('recognizes %s', (url) => {
    expect(parseVideoUrl(url)).toEqual({ ok: true, id: ID })
  })

  it.each([
    ['https://example.com/abcdefghijk', 'invalid_url'],
    [`https://vimeo.com/watch?v=${ID}`, 'invalid_url'],
    ['https://www.youtube.com/watch?v=short', 'invalid_url'],
    ['https://www.youtube.com/', 'invalid_url'],
    ['', 'invalid_url'],
    ['https://www.youtube.com/playlist?list=PLxxxxxxxxx', 'unsupported_url'],
    ['https://www.youtube.com/@channelname', 'unsupported_url'],
  ])('refuses %s (%s)', (url, reason) => {
    expect(parseVideoUrl(url)).toEqual({ ok: false, reason })
  })
})

describe('formatTimestamp', () => {
  it.each([
    [0, '0:00'],
    [754, '12:34'],
    [6125, '1:42:05'],
    [59.9, '0:59'],
  ])('%s → %s', (seconds, text) => expect(formatTimestamp(seconds)).toBe(text))

  it('counts the elapsed time', () => {
    const start = '2026-12-18T10:00:00Z'
    expect(elapsedSince(start, Date.parse('2026-12-18T10:01:05Z'))).toBe('1:05')
  })
})

describe('safeNext', () => {
  it.each([
    ['/history?q=x', '/history?q=x'],
    ['/', '/'],
    ['//evil.example', '/'],
    ['https://evil.example/x', '/'],
    ['/\\evil.example', '/'],
    [null, '/'],
    ['', '/'],
  ])('%s → %s', (value, expected) => expect(safeNext(value)).toBe(expected))
})

describe('browserLanguage', () => {
  it('takes the first known language, else English', () => {
    expect(browserLanguage(['de-DE', 'it-IT', 'en'])).toBe('it')
    expect(browserLanguage(['en-GB'])).toBe('en')
    expect(browserLanguage(['fr'])).toBe('en')
    expect(browserLanguage([])).toBe('en')
  })
})
