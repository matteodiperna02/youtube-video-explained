import { HttpResponse, http } from 'msw'
import { setupServer } from 'msw/node'

import { analytics, errorBody, historyItem, quota, user } from './fixtures'

/** Default answers: a logged-in user with one video. Tests override what they need. */
export const defaultHandlers = [
  http.get('*/api/auth/me', () => HttpResponse.json(user)),
  http.get('*/api/limits', () => HttpResponse.json({ daily_limit: 20, max_video_seconds: 10800 })),
  http.get('*/api/analyses/quota', () => HttpResponse.json(quota)),
  http.get('*/api/history', () => HttpResponse.json({ items: [historyItem()] })),
  http.get('*/api/history/:id/entry', ({ params }) =>
    HttpResponse.json(historyItem({ report_id: Number(params.id) })),
  ),
  http.get('*/api/projects', () => HttpResponse.json({ items: [] })),
  http.get('*/api/analytics', () => HttpResponse.json(analytics())),
  http.post('*/api/auth/logout', () => new HttpResponse(null, { status: 204 })),
]

export const server = setupServer(...defaultHandlers)

export const loggedOut = () =>
  server.use(
    http.get('*/api/auth/me', () =>
      HttpResponse.json(errorBody('not_authenticated', 'You are not logged in.'), { status: 401 }),
    ),
  )
