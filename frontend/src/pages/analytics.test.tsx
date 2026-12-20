/** Analytics page (TODO item 5). */
import { screen, within } from '@testing-library/react'
import { HttpResponse, http } from 'msw'
import { describe, expect, it } from 'vitest'

import { analytics, errorBody } from '@/test/fixtures'
import { location, renderApp } from '@/test/render'
import { server } from '@/test/server'

describe('analytics page', () => {
  it('is in the sidebar', async () => {
    const { user } = renderApp('/history')
    await user.click(await screen.findByRole('link', { name: 'Analytics' }))
    expect(await screen.findByRole('heading', { name: 'Analytics', level: 1 })).toBeInTheDocument()
  })

  it('shows the totals, the days and the reasons of the failures', async () => {
    renderApp('/analytics')
    expect(await screen.findByText('Videos analyzed')).toBeInTheDocument()
    expect(screen.getByText('3 new · 2 from the cache')).toBeInTheDocument()
    expect(screen.getByText('$0.012')).toBeInTheDocument()
    expect(screen.getByText('1 h 30 min')).toBeInTheDocument()
    expect(screen.getByText('38 s')).toBeInTheDocument()

    const days = screen.getByRole('list', { name: 'Analyses per day' })
    expect(within(days).getAllByRole('listitem')).toHaveLength(7)
    expect(within(days).getByLabelText(/2 new, 0 from the cache, 1 failed$/)).toBeInTheDocument()

    const failures = screen.getByRole('region', { name: 'Why analyses failed' })
    expect(within(failures).getByText('No transcript')).toBeInTheDocument()
    const languages = screen.getByRole('region', { name: 'Summary languages' })
    expect(within(languages).getByText('Italiano')).toBeInTheDocument()

    // The table view: only the days with analyses, newest first
    const rows = screen.getAllByRole('row', { hidden: true })
    expect(rows).toHaveLength(3)
  })

  it('asks the period chosen, in the URL, with the time zone', async () => {
    const asked: URLSearchParams[] = []
    server.use(
      http.get('*/api/analytics', ({ request }) => {
        asked.push(new URL(request.url).searchParams)
        return HttpResponse.json(analytics())
      }),
    )
    const { user, router } = renderApp('/analytics')
    await screen.findByText('Videos analyzed')
    expect(asked[0].get('period')).toBe('30')
    expect(asked[0].get('tz')).toBeTruthy()

    await user.click(screen.getByRole('radio', { name: '90 days' }))
    expect(location(router)).toBe('/analytics?period=90')
    expect(asked.at(-1)?.get('period')).toBe('90')
  })

  it('invites to analyze a first video when there is nothing yet', async () => {
    server.use(
      http.get('*/api/analytics', () =>
        HttpResponse.json(
          analytics({ first_run_at: null, start: null, per_day: [], new: 0, cached: 0, failed: 0 }),
        ),
      ),
    )
    renderApp('/analytics')
    expect(await screen.findByText('No analyses yet')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Analyze your first video' })).toBeInTheDocument()
  })

  it('says when the analysis log is off', async () => {
    server.use(
      http.get('*/api/analytics', () => HttpResponse.json(analytics({ log_enabled: false }))),
    )
    renderApp('/analytics')
    expect(await screen.findByText('The analysis log is off')).toBeInTheDocument()
  })

  it('shows months past 92 days', async () => {
    const days = Array.from({ length: 120 }, (_, i) => {
      const d = new Date(Date.UTC(2026, 7, 22 + i))
      return { date: d.toISOString().slice(0, 10), done: i % 3, cached: 0, error: 0 }
    })
    server.use(
      http.get('*/api/analytics', () =>
        HttpResponse.json(analytics({ days: null, start: days[0].date, per_day: days })),
      ),
    )
    renderApp('/analytics?period=all')
    const months = await screen.findByRole('list', { name: 'Analyses per month' })
    expect(within(months).getAllByRole('listitem')).toHaveLength(5) // Aug to Dec
    expect(screen.getByRole('radio', { name: 'All' })).toBeChecked()
  })

  it('says when the numbers could not be loaded, and tries again', async () => {
    let calls = 0
    server.use(
      http.get('*/api/analytics', () => {
        calls += 1
        return calls === 1
          ? HttpResponse.json(errorBody('internal_error', 'Boom'), { status: 500 })
          : HttpResponse.json(analytics())
      }),
    )
    const { user } = renderApp('/analytics')
    expect(await screen.findByText('The analytics could not be loaded.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Videos analyzed')).toBeInTheDocument()
  })

  it('a period without analyses keeps the totals and says so in the chart', async () => {
    server.use(
      http.get('*/api/analytics', () =>
        HttpResponse.json(
          analytics({
            new: 0,
            cached: 0,
            failed: 0,
            avg_seconds: null,
            avg_cost_usd: null,
            per_day: analytics().per_day.map((d) => ({ ...d, done: 0, cached: 0, error: 0 })),
            failures: [],
            languages: [],
          }),
        ),
      ),
    )
    renderApp('/analytics')
    expect(await screen.findByText('No analyses in this period.')).toBeInTheDocument()
    expect(screen.getByText('No failed analyses in this period.')).toBeInTheDocument()
    expect(screen.getByText('No reports in this period.')).toBeInTheDocument()
    expect(screen.getByText('No new analyses')).toBeInTheDocument()
    expect(screen.queryByText('Show as a table')).not.toBeInTheDocument()
  })
})
