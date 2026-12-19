import { screen, waitFor, within } from '@testing-library/react'
import { HttpResponse, http } from 'msw'
import { describe, expect, it } from 'vitest'

import { errorBody, historyItem, report } from '@/test/fixtures'
import { location, renderApp } from '@/test/render'
import { server } from '@/test/server'

const withReport = () =>
  server.use(
    http.get('*/api/history/7', ({ request }) =>
      new URL(request.url).searchParams.get('format') === 'md'
        ? HttpResponse.text('# Report')
        : HttpResponse.json(report),
    ),
  )

describe('report page', () => {
  it('shows every part, with headings in the summary language', async () => {
    withReport()
    renderApp('/reports/7')
    expect(
      await screen.findByRole('heading', { level: 1, name: report.video.title }),
    ).toBeInTheDocument()
    const article = screen.getByRole('article')
    expect(article).toHaveAttribute('lang', 'it')
    for (const heading of ['Sintesi', 'Punti chiave', 'Sezioni', 'Conclusioni']) {
      expect(within(article).getAllByText(heading).length).toBeGreaterThan(0)
    }
    expect(screen.getByText(report.summary.tldr)).toBeInTheDocument()
    expect(screen.getByText('Primo punto')).toBeInTheDocument()
    expect(screen.getByText('I vaccini funzionano.')).toBeInTheDocument()
    expect(screen.getByText(/Sottotitoli generati automaticamente/)).toBeInTheDocument()
    // Tools in the interface language (English), the other summary language offered.
    expect(screen.getByRole('button', { name: 'Copy summary (Markdown)' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Summary in English' })).toBeInTheDocument()
    expect(document.title).toContain(report.video.title)
  })

  it('loads YouTube only on demand, at the chosen timestamp', async () => {
    withReport()
    const { user, container } = renderApp('/reports/7')
    await screen.findByRole('heading', { level: 1 })
    expect(container.querySelector('iframe')).toBeNull()
    await user.click(screen.getByRole('link', { name: '4:15: riproduci da qui' }))
    const iframe = container.querySelector('iframe')
    expect(iframe?.src).toContain('youtube-nocookie.com/embed/')
    expect(iframe?.src).toContain('start=255')
  })

  it('download links ask for a file', async () => {
    withReport()
    const { user } = renderApp('/reports/7')
    await user.click(await screen.findByRole('button', { name: 'Download' }))
    const items = await screen.findAllByRole('menuitem')
    expect(items.map((item) => item.textContent)).toEqual(['PDF', 'Markdown (.md)', 'JSON'])
    for (const [name, format] of [
      ['PDF', 'pdf'],
      ['Markdown (.md)', 'md'],
      ['JSON', 'json'],
    ]) {
      expect(screen.getByRole('menuitem', { name })).toHaveAttribute(
        'href',
        `/api/history/7?format=${format}&download=true`,
      )
    }
  })

  it('removes the report after a confirmation', async () => {
    withReport()
    let removed = false
    server.use(
      http.delete('*/api/history/7', () => {
        removed = true
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const { router, user } = renderApp('/reports/7')
    await user.click(await screen.findByRole('button', { name: 'Remove from history' }))
    const dialog = await screen.findByRole('alertdialog')
    expect(removed).toBe(false)
    await user.click(within(dialog).getByRole('button', { name: 'Remove' }))
    await waitFor(() => expect(location(router)).toBe('/history'))
    expect(removed).toBe(true)
    expect(await screen.findByText('Removed from your history.')).toBeInTheDocument()
  })

  it('a report of another user is a not-found page', async () => {
    server.use(
      http.get('*/api/history/9', () =>
        HttpResponse.json(errorBody('report_not_found', 'Not yours.'), { status: 404 }),
      ),
    )
    renderApp('/reports/9')
    expect(await screen.findByText('This report is not in your account.')).toBeInTheDocument()
  })
})

describe('history', () => {
  it('searches while typing, keeps the search in the URL, shows empty results', async () => {
    const searches: (string | null)[] = []
    server.use(
      http.get('*/api/history', ({ request }) => {
        const search = new URL(request.url).searchParams.get('search')
        const limit = new URL(request.url).searchParams.get('limit')
        if (limit === '100') searches.push(search)
        return HttpResponse.json({ items: search === 'zzz' ? [] : [historyItem()] })
      }),
    )
    const { router, user } = renderApp('/history')
    expect(await screen.findByText('1 video.')).toBeInTheDocument()
    await user.type(screen.getByRole('searchbox', { name: 'Search by title' }), 'zzz')
    expect(await screen.findByText('No videos match “zzz”.')).toBeInTheDocument()
    expect(location(router)).toBe('/history?q=zzz')
    // One request for the whole word, not one per letter.
    expect(searches).toEqual([null, 'zzz'])
    await user.click(screen.getByRole('button', { name: 'Show all' }))
    expect(await screen.findByText('1 video.')).toBeInTheDocument()
  })

  it('invites to analyze the first video when the history is empty', async () => {
    server.use(http.get('*/api/history', () => HttpResponse.json({ items: [] })))
    renderApp('/history')
    expect(await screen.findByText('You have not analyzed any video yet.')).toBeInTheDocument()
  })
})
