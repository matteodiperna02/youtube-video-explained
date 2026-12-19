/** Analytics page (TODO item 5). */
import { screen, within } from '@testing-library/react'
import { HttpResponse, http } from 'msw'
import { describe, expect, it } from 'vitest'

import { analytics } from '@/test/fixtures'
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
})
