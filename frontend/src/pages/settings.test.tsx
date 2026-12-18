import { screen, waitFor } from '@testing-library/react'
import { HttpResponse, http } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { api } from '@/api/client'

import { getPreferences } from '@/lib/preferences'
import { errorBody, user } from '@/test/fixtures'
import { renderApp } from '@/test/render'
import { server } from '@/test/server'

describe('settings', () => {
  it('shows a wrong current password under its field', async () => {
    server.use(
      http.post('*/api/account/password', () =>
        HttpResponse.json(
          errorBody('wrong_password', 'The current password is wrong.', 'current_password'),
          { status: 400 },
        ),
      ),
    )
    const { user: u } = renderApp('/settings')
    await u.type(await screen.findByLabelText('Current password'), 'not mine')
    await u.type(screen.getByLabelText('New password'), 'a new password')
    await u.type(screen.getByLabelText('Repeat the new password'), 'a new password')
    await u.click(screen.getByRole('button', { name: 'Update password' }))
    expect(await screen.findByText('The current password is wrong.')).toBeInTheDocument()
    expect(screen.getByLabelText('Current password')).toHaveAttribute('aria-invalid', 'true')
  })

  it('changes the password and clears the form', async () => {
    let body: unknown
    server.use(
      http.post('*/api/account/password', async ({ request }) => {
        body = await request.json()
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const { user: u } = renderApp('/settings')
    await u.type(await screen.findByLabelText('Current password'), 'correct horse')
    await u.type(screen.getByLabelText('New password'), 'a new password')
    await u.type(screen.getByLabelText('Repeat the new password'), 'a new password')
    await u.click(screen.getByRole('button', { name: 'Update password' }))
    expect(await screen.findByText(/Password updated/)).toBeInTheDocument()
    expect(body).toEqual({ current_password: 'correct horse', new_password: 'a new password' })
    await waitFor(() => expect(screen.getByLabelText('Current password')).toHaveValue(''))
  })

  it('uploads a picture as soon as it is chosen and refuses wrong files', async () => {
    // jsdom files cannot go through Node's fetch: the API call itself is replaced here
    // (the backend tests cover the real upload).
    const put = vi.spyOn(api, 'PUT').mockResolvedValue({
      data: { ...user, avatar_url: '/api/account/avatar/a.webp' },
      response: new Response(null, { status: 200 }),
    } as never)
    const { user: u } = renderApp('/settings')
    const input = await screen.findByLabelText('Choose a picture')
    await u.upload(input, new File(['x'], 'notes.pdf', { type: 'application/pdf' }))
    expect(await screen.findByText('Use a PNG, JPEG, WebP or GIF picture.')).toBeInTheDocument()
    expect(put).not.toHaveBeenCalled()
    await u.upload(input, new File(['png'], 'me.png', { type: 'image/png' }))
    expect(await screen.findByText('Profile picture updated.')).toBeInTheDocument()
    expect(put).toHaveBeenCalledOnce()
    expect(
      (put.mock.calls[0][1] as unknown as { body: FormData }).body.get('avatar'),
    ).toBeInstanceOf(File)
    expect(await screen.findByRole('button', { name: 'Remove' })).toBeInTheDocument()
  })

  it('changes theme and language at once', async () => {
    const { user: u } = renderApp('/settings')
    await u.click(await screen.findByRole('radio', { name: 'Dark' }))
    expect(getPreferences().theme).toBe('dark')
    expect(document.documentElement).toHaveClass('dark')
    await u.click(screen.getByRole('radio', { name: 'Italiano' }))
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Impostazioni' }),
    ).toBeInTheDocument()
    expect(document.documentElement.lang).toBe('it')
    expect(localStorage.getItem('yve.lang')).toBe('it')
  })
})
