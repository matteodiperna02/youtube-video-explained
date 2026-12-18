import { HttpResponse, type JsonBodyType, http } from 'msw'
import { describe, expect, it } from 'vitest'

import { setPreferences } from '@/lib/preferences'
import { errorBody, user } from '@/test/fixtures'
import { server } from '@/test/server'

import { ApiError, CSRF_HEADER, api, toApiError, unwrap } from './client'

function capture(
  method: 'get' | 'post' | 'put' | 'delete',
  path: string,
  body: JsonBodyType = user,
) {
  const seen: Request[] = []
  server.use(
    http[method](`*${path}`, ({ request }) => {
      seen.push(request.clone())
      return HttpResponse.json(body)
    }),
  )
  return seen
}

describe('api client', () => {
  it('sends the CSRF token on unsafe requests only', async () => {
    const posts = capture('post', '/api/auth/login')
    const gets = capture('get', '/api/auth/me')
    await api.POST('/api/auth/login', { body: { email: 'a@b.co', password: 'x' } })
    await api.GET('/api/auth/me')
    expect(posts[0].headers.get(CSRF_HEADER)).toBe('test-csrf-token')
    expect(gets[0].headers.get(CSRF_HEADER)).toBeNull()
  })

  it('asks for a CSRF token when the browser has none yet', async () => {
    document.cookie = 'csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/'
    server.use(http.get('*/api/auth/csrf', () => HttpResponse.json({ csrf_token: 'fresh' })))
    const deletes = capture('delete', '/api/history/3', null)
    await api.DELETE('/api/history/{report_id}', { params: { path: { report_id: 3 } } })
    expect(deletes[0].headers.get(CSRF_HEADER)).toBe('fresh')
  })

  it('sends the interface language', async () => {
    setPreferences({ language: 'it' })
    const gets = capture('get', '/api/auth/me')
    await api.GET('/api/auth/me')
    expect(gets[0].headers.get('Accept-Language')).toBe('it')
  })

  it('turns error answers into ApiError', async () => {
    server.use(
      http.post('*/api/auth/register', () =>
        HttpResponse.json(errorBody('email_taken', 'Esiste già', 'email'), { status: 400 }),
      ),
    )
    const result = await api.POST('/api/auth/register', {
      body: { email: 'a@b.co', password: 'long enough' },
    })
    expect(() => unwrap(result)).toThrow(ApiError)
    try {
      unwrap(result)
    } catch (e) {
      expect(e).toMatchObject({
        status: 400,
        code: 'email_taken',
        message: 'Esiste già',
        field: 'email',
      })
    }
  })

  it('maps answers without the error body', () => {
    expect(toApiError(422, { detail: [] })).toMatchObject({ code: 'invalid_request', field: null })
    expect(toApiError(502, 'Bad gateway')).toMatchObject({ code: 'http_error', status: 502 })
  })
})
