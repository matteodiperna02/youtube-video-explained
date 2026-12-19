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
  const ago = (s: number) => new Date(Date.now() - s * 1000).toISOString()
  const video = { title: 'How rockets work', channel: 'Space channel', duration_seconds: 754 }

  it('shows the real stages and opens the report when done', async () => {
    let calls = 0
    server.use(
      http.get('*/api/analyses/j1', () => {
        calls += 1
        return HttpResponse.json(
          calls === 1
            ? job({
                job_id: 'j1',
                status: 'running',
                created_at: ago(20),
                progress: {
                  stage: 'summarize',
                  steps: [
                    { stage: 'metadata', started_at: ago(18) },
                    { stage: 'transcript', started_at: ago(17) },
                    { stage: 'summarize', started_at: ago(12) },
                  ],
                  chunks_total: null,
                  chunks_done: 0,
                  video,
                },
              })
            : job({ job_id: 'j1', status: 'done', report_id: 7 }),
        )
      }),
    )
    const { router } = renderApp('/jobs/j1')
    expect(await screen.findByRole('heading', { name: 'How rockets work' })).toBeInTheDocument()
    expect(screen.getByText('Space channel')).toBeInTheDocument()
    expect(screen.getByText('12:34')).toBeInTheDocument()
    expect(screen.getByText('Writing the summary…')).toBeInTheDocument()
    const steps = within(screen.getByRole('list', { name: 'Progress' })).getAllByRole('listitem')
    expect(steps.map((li) => li.textContent?.replace(/\d+:\d\d/g, '').trim())).toEqual([
      'In the queue (done)',
      'Video details (done)',
      'Transcript (done)',
      'Summary (in progress)The AI reads the whole transcript and writes the report.',
      'Saving the report (to do)',
    ])
    expect(steps[3]).toHaveAttribute('aria-current', 'step')
    expect(within(steps[2]).getByText('0:05')).toBeInTheDocument() // 17 s - 12 s, real
    expect(screen.queryByText(/%/)).not.toBeInTheDocument()
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument() // one call: no count
    await waitFor(() => expect(location(router)).toBe('/reports/7'), { timeout: 4000 })
  })

  it('counts the parts of a long video', async () => {
    server.use(
      http.get('*/api/analyses/j4', () =>
        HttpResponse.json(
          job({
            job_id: 'j4',
            status: 'running',
            progress: {
              stage: 'map',
              steps: [
                { stage: 'metadata', started_at: ago(30) },
                { stage: 'transcript', started_at: ago(29) },
                { stage: 'map', started_at: ago(25) },
              ],
              chunks_total: 8,
              chunks_done: 3,
              video,
            },
          }),
        ),
      ),
    )
    renderApp('/jobs/j4')
    const meter = await screen.findByRole('progressbar', { name: 'Parts summarized' })
    expect(meter).toHaveAttribute('aria-valuenow', '3')
    expect(meter).toHaveAttribute('aria-valuemax', '8')
    expect(screen.getByText('Summarizing the parts: 3 of 8…')).toBeInTheDocument()
    expect(screen.getByText('Long video: 8 parts summarized in parallel.')).toBeInTheDocument()
    expect(screen.getByText('Joining the parts')).toBeInTheDocument()
    expect(screen.queryByText('Summary')).not.toBeInTheDocument()
    await waitFor(() =>
      expect(document.title).toBe('3/8 · Analyzing a video · YouTube video explained'),
    )
  })

  it('a queued job waits in the queue', async () => {
    server.use(http.get('*/api/analyses/j5', () => HttpResponse.json(job({ job_id: 'j5' }))))
    renderApp('/jobs/j5')
    expect(await screen.findByText('Waiting to start…')).toBeInTheDocument()
    expect(screen.getByText('In the queue').closest('li')).toHaveAttribute('aria-current', 'step')
    // The title is not known yet: the link of the video stands in for it.
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(
      `youtube.com/watch?v=${VIDEO_ID}`,
    )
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
            progress: {
              stage: 'transcript',
              steps: [
                { stage: 'metadata', started_at: new Date().toISOString() },
                { stage: 'transcript', started_at: new Date().toISOString() },
              ],
              chunks_total: null,
              chunks_done: 0,
              video: null,
            },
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
    expect(screen.getByText('Transcript').closest('p')).toHaveTextContent('(stopped here)')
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
