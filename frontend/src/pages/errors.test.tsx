/** Error pages (Phase 8): unknown addresses and pages that break never show a stack trace. */
import { screen } from '@testing-library/react'
import { HttpResponse, http } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { renderApp } from '@/test/render'
import { server } from '@/test/server'

describe('error pages', () => {
  it('an unknown address shows "Page not found" with a way home', async () => {
    renderApp('/no/such/page')
    expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to the home page' })).toHaveAttribute('href', '/')
  })

  it('a page that breaks shows a friendly message', async () => {
    const logged = vi.spyOn(console, 'error').mockImplementation(() => {})
    // An answer the page cannot read (the API changed without the frontend)
    server.use(http.get('*/api/analytics', () => HttpResponse.json({ first_run_at: 'x' })))
    renderApp('/analytics')
    expect(await screen.findByRole('heading', { name: 'Something went wrong' })).toBeInTheDocument()
    expect(screen.getByText(/Reload it, or try again in a minute/)).toBeInTheDocument()
    expect(logged).toHaveBeenCalled()
  })
})
