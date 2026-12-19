/**
 * The only way the frontend talks to the backend: `/api`, typed from the backend's
 * OpenAPI schema (`npm run gen:api` → schema.d.ts).
 *
 * - Cookies: same origin (Vite proxies /api in development, FastAPI serves the build in
 *   production), so the HttpOnly session cookie travels by itself.
 * - CSRF: every unsafe request repeats the `csrftoken` cookie in `X-CSRF-Token`
 *   ("double submit cookie", backend/app/web/deps.py).
 * - Language: `Accept-Language` is the interface language, so the API's error messages
 *   arrive already translated.
 * - Errors: every non-2xx answer becomes an `ApiError` with `code`, `message`, `field`.
 */
import createClient, { type Middleware } from 'openapi-fetch'

import { getPreferences } from '@/lib/preferences'

import type { components, paths } from './schema'

export type Schemas = components['schemas']
export type User = Schemas['UserOut']
export type Analysis = Schemas['AnalysisOut']
export type HistoryItem = Schemas['HistoryItemOut']
export type Quota = Schemas['QuotaOut']
export type Project = Schemas['ProjectOut']
export type Analytics = Schemas['AnalyticsOut']
export type Report = Schemas['Report']

export const CSRF_COOKIE = 'csrftoken'
export const CSRF_HEADER = 'X-CSRF-Token'
const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS'])

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly field: string | null

  constructor(status: number, code: string, message: string, field: string | null = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.field = field
  }
}

export function readCookie(name: string): string | null {
  for (const part of document.cookie.split(';')) {
    const [key, ...value] = part.trim().split('=')
    if (key === name) return decodeURIComponent(value.join('='))
  }
  return null
}

const origin = () => globalThis.location?.origin ?? 'http://localhost'

async function csrfToken(): Promise<string> {
  const cookie = readCookie(CSRF_COOKIE)
  if (cookie) return cookie
  // First request of this browser: the backend sets the cookie and returns its value.
  const response = await fetch(`${origin()}/api/auth/csrf`, { credentials: 'same-origin' })
  const body = (await response.json()) as { csrf_token: string }
  return readCookie(CSRF_COOKIE) ?? body.csrf_token
}

const headers: Middleware = {
  async onRequest({ request }) {
    request.headers.set('Accept-Language', getPreferences().language)
    if (!SAFE_METHODS.has(request.method)) {
      request.headers.set(CSRF_HEADER, await csrfToken())
    }
    return request
  },
}

export const api = createClient<paths>({
  baseUrl: origin(),
  credentials: 'same-origin',
  // Read at every call (not kept from import time), so test doubles of fetch apply.
  fetch: (request) => globalThis.fetch(request),
})
api.use(headers)

/** Turns the body of an error answer into an ApiError. */
export function toApiError(status: number, body: unknown): ApiError {
  const error = (body as { error?: { code?: string; message?: string; field?: string | null } })
    ?.error
  if (error?.code) return new ApiError(status, error.code, error.message ?? '', error.field ?? null)
  if (status === 422) return new ApiError(status, 'invalid_request', 'Invalid request.')
  return new ApiError(status, 'http_error', `Request failed (${status}).`)
}

/** `const data = unwrap(await api.GET(...))`: the data, or throws ApiError. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (!result.response.ok) throw toApiError(result.response.status, result.error)
  return result.data as T
}

/** URL of a report file, with `Content-Disposition: attachment` (plain link, same origin). */
export function reportFileUrl(reportId: number, format: 'md' | 'json' | 'pdf') {
  return `/api/history/${reportId}?format=${format}&download=true`
}
