import { screen, waitFor, within } from '@testing-library/react'
import { HttpResponse, http } from 'msw'
import { describe, expect, it } from 'vitest'

import { VIDEO_ID, errorBody, job } from '@/test/fixtures'
import { location, renderApp } from '@/test/render'
import { server } from '@/test/server'

describe('home', () => {
  it('recognizes a pasted link and shows the quota', async () => {
    const { user } = renderApp('/')
    expect(await screen.findByText(/18 of 20 new analyses left/)).toBeInTheDocument()
    await user.type(screen.getByLabelText('YouTube link'), `https://youtu.be/${VIDEO_ID}`)
    expect(await screen.findByText(/YouTube video recognized/)).toBeInTheDocument()
  })

  it('a new video opens the job page; the summary language is sent', async () => {
    let body: unknown
    server.use(
      http.post('*/api/analyses', async ({ request }) => {
        body = await request.json()
        return HttpResponse.json(job({ job_id: 'abc' }), { status: 202 })
      }),
      http.get('*/api/analyses/abc', () => HttpResponse.json(job({ job_id: 'abc' }))),
    )
    const { router, user } = renderApp('/')
    await user.type(await screen.findByLabelText('YouTube link'), VIDEO_ID)
    await user.click(screen.getByRole('radio', { name: 'English' }))
    await user.click(screen.getByRole('button', { name: 'Analyze' }))
    await waitFor(() => expect(location(router)).toBe('/jobs/abc'))
    expect(body).toEqual({ url: VIDEO_ID, language: 'en' })
  })

  it('a video already analyzed opens its report at once', async () => {
    server.use(
      http.post('*/api/analyses', () =>
        HttpResponse.json(job({ job_id: null, status: 'done', from_cache: true, report_id: 7 })),
      ),
    )
    const { router, user } = renderApp('/')
    await user.type(await screen.findByLabelText('YouTube link'), VIDEO_ID)
    await user.click(screen.getByRole('button', { name: 'Analyze' }))
    await waitFor(() => expect(location(router)).toBe('/reports/7'))
  })

  it('shows the API message under the link (daily limit)', async () => {
    server.use(
      http.post('*/api/analyses', () =>
        HttpResponse.json(errorBody('daily_limit', 'You reached the limit of 20 new analyses.'), {
          status: 429,
        }),
      ),
    )
    const { user } = renderApp('/')
    await user.type(await screen.findByLabelText('YouTube link'), VIDEO_ID)
    await user.click(screen.getByRole('button', { name: 'Analyze' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('limit of 20 new analyses')
    expect(screen.getByLabelText('YouTube link')).toHaveAttribute('aria-invalid', 'true')
  })

  it('an empty link is refused without a request', async () => {
    const { user } = renderApp('/')
    await user.click(await screen.findByRole('button', { name: 'Analyze' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Paste the link of a YouTube video.')
  })
})

describe('job page', () => {
  it('shows only real states and opens the report when done', async () => {
    let calls = 0
    server.use(
      http.get('*/api/analyses/j1', () => {
        calls += 1
        return HttpResponse.json(
          calls === 1
            ? job({ job_id: 'j1', status: 'running' })
            : job({ job_id: 'j1', status: 'done', report_id: 7 }),
        )
      }),
    )
    const { router } = renderApp('/jobs/j1')
    expect(
      await screen.findByText('Reading the transcript and writing the summary…'),
    ).toBeInTheDocument()
    const steps = screen.getByRole('list', { name: 'Progress' })
    expect(within(steps).getByText('Reading and summarizing').closest('li')).toHaveAttribute(
      'aria-current',
      'step',
    )
    expect(screen.queryByText(/%/)).not.toBeInTheDocument()
    await waitFor(() => expect(location(router)).toBe('/reports/7'), { timeout: 4000 })
  })

  it('shows the error and tries again with the same link and language', async () => {
    let retried: unknown
    server.use(
      http.get('*/api/analyses/j2', () =>
        HttpResponse.json(
          job({
            job_id: 'j2',
            status: 'error',
            language: 'en',
            error: { code: 'youtube_blocked', message: 'YouTube is not answering.', field: null },
          }),
        ),
      ),
      http.post('*/api/analyses', async ({ request }) => {
        retried = await request.json()
        return HttpResponse.json(job({ job_id: 'j3' }), { status: 202 })
      }),
      http.get('*/api/analyses/j3', () => HttpResponse.json(job({ job_id: 'j3' }))),
    )
    const { router, user } = renderApp('/jobs/j2')
    expect(await screen.findByText('YouTube is not answering.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    await waitFor(() => expect(location(router)).toBe('/jobs/j3'))
    expect(retried).toEqual({ url: `https://www.youtube.com/watch?v=${VIDEO_ID}`, language: 'en' })
  })

  it('an unknown job is a not-found page', async () => {
    server.use(
      http.get('*/api/analyses/nope', () =>
        HttpResponse.json(errorBody('job_not_found', 'No analysis.'), { status: 404 }),
      ),
    )
    renderApp('/jobs/nope')
    expect(await screen.findByText('This analysis is not in your account.')).toBeInTheDocument()
  })
})
