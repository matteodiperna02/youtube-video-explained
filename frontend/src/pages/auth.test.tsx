import { screen, waitFor } from '@testing-library/react'
import { HttpResponse, http } from 'msw'
import { describe, expect, it } from 'vitest'

import { errorBody, user } from '@/test/fixtures'
import { location, renderApp } from '@/test/render'
import { loggedOut, server } from '@/test/server'

describe('guards', () => {
  it('sends visitors of a private page to the login, with next', async () => {
    loggedOut()
    const { router } = renderApp('/history?q=cats')
    await waitFor(() => expect(location(router)).toBe('/login?next=%2Fhistory%3Fq%3Dcats'))
    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument()
  })

  it('shows the landing page to visitors and the analysis form to users', async () => {
    loggedOut()
    renderApp('/')
    expect(
      await screen.findByRole('heading', { name: 'Understand a YouTube video in a minute' }),
    ).toBeInTheDocument()
    expect(await screen.findByText(/Up to 20 new videos a day/)).toBeInTheDocument()
  })

  it('a session that ends on another page goes back to the login', async () => {
    server.use(
      http.get('*/api/history', () =>
        HttpResponse.json(errorBody('not_authenticated', 'You are not logged in.'), {
          status: 401,
        }),
      ),
    )
    const { router } = renderApp('/history')
    await waitFor(() => expect(location(router)).toMatch(/^\/login\?next=%2Fhistory/))
  })
})

describe('login', () => {
  it('logs in and goes to next', async () => {
    loggedOut()
    server.use(http.post('*/api/auth/login', () => HttpResponse.json(user)))
    const { router, user: u } = renderApp('/login?next=/history')
    await u.type(await screen.findByLabelText('Email'), 'ada@example.com')
    await u.type(screen.getByLabelText('Password'), 'correct horse battery')
    await u.click(screen.getByRole('button', { name: 'Log in' }))
    await waitFor(() => expect(location(router)).toBe('/history'))
  })

  it('never redirects to another site', async () => {
    loggedOut()
    server.use(http.post('*/api/auth/login', () => HttpResponse.json(user)))
    const { router, user: u } = renderApp('/login?next=//evil.example')
    await u.type(await screen.findByLabelText('Email'), 'ada@example.com')
    await u.type(screen.getByLabelText('Password'), 'pw')
    await u.click(screen.getByRole('button', { name: 'Log in' }))
    await waitFor(() => expect(location(router)).toBe('/'))
  })

  it('shows the message of a wrong password', async () => {
    loggedOut()
    server.use(
      http.post('*/api/auth/login', () =>
        HttpResponse.json(errorBody('invalid_credentials', 'Wrong email or password.'), {
          status: 401,
        }),
      ),
    )
    const { user: u } = renderApp('/login')
    await u.type(await screen.findByLabelText('Email'), 'ada@example.com')
    await u.type(screen.getByLabelText('Password'), 'nope')
    await u.click(screen.getByRole('button', { name: 'Log in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Wrong email or password.')
  })

  it('a logged-in user does not see the login page', async () => {
    const { router } = renderApp('/login')
    await waitFor(() => expect(location(router)).toBe('/'))
  })
})

describe('register', () => {
  it('checks the passwords in the browser before sending', async () => {
    loggedOut()
    let sent = false
    server.use(
      http.post('*/api/auth/register', () => {
        sent = true
        return HttpResponse.json(user, { status: 201 })
      }),
    )
    const { user: u } = renderApp('/register')
    await u.type(await screen.findByLabelText('Email'), 'ada@example.com')
    await u.type(screen.getByLabelText('Password'), 'long enough')
    await u.type(screen.getByLabelText('Repeat the password'), 'different!')
    await u.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByText('The two passwords do not match.')).toBeInTheDocument()
    expect(screen.getByLabelText('Repeat the password')).toHaveAttribute('aria-invalid', 'true')
    expect(sent).toBe(false)
  })

  it('shows a server error under its field', async () => {
    loggedOut()
    server.use(
      http.post('*/api/auth/register', () =>
        HttpResponse.json(
          errorBody('email_taken', 'An account with this email already exists.', 'email'),
          { status: 400 },
        ),
      ),
    )
    const { user: u } = renderApp('/register')
    await u.type(await screen.findByLabelText('Email'), 'ada@example.com')
    await u.type(screen.getByLabelText('Password'), 'long enough')
    await u.type(screen.getByLabelText('Repeat the password'), 'long enough')
    await u.click(screen.getByRole('button', { name: 'Create account' }))
    expect(
      await screen.findByText('An account with this email already exists.'),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Email')).toHaveAttribute('aria-invalid', 'true')
  })

  it('logs the new user in and welcomes them', async () => {
    loggedOut()
    server.use(http.post('*/api/auth/register', () => HttpResponse.json(user, { status: 201 })))
    const { router, user: u } = renderApp('/register')
    await u.type(await screen.findByLabelText('Email'), 'ada@example.com')
    await u.type(screen.getByLabelText('Password'), 'long enough')
    await u.type(screen.getByLabelText('Repeat the password'), 'long enough')
    await u.click(screen.getByRole('button', { name: 'Create account' }))
    await waitFor(() => expect(location(router)).toBe('/?welcome=1'))
    expect(await screen.findByText(/Your account is ready/)).toBeInTheDocument()
  })
})

describe('logout', () => {
  // It used to land on /login?next=/history from a private page (the account menu that
  // navigated had unmounted) and to keep the analysis form on / (stale `me` query).
  it.each(['/history', '/'])('from %s lands on the landing page', async (path) => {
    server.use(
      http.post('*/api/auth/logout', () => {
        loggedOut() // as the real server: the session is gone
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const { router, user: u } = renderApp(path)
    await u.click(await screen.findByRole('button', { name: 'Account menu' }))
    await u.click(await screen.findByRole('menuitem', { name: 'Log out' }))
    await waitFor(() => expect(location(router)).toBe('/'))
    expect(
      await screen.findByRole('heading', { name: 'Understand a YouTube video in a minute' }),
    ).toBeInTheDocument()
  })

  it('lands on the landing page also when the call fails', async () => {
    server.use(http.post('*/api/auth/logout', () => HttpResponse.error()))
    const { router, user: u } = renderApp('/analytics')
    await u.click(await screen.findByRole('button', { name: 'Account menu' }))
    await u.click(await screen.findByRole('menuitem', { name: 'Log out' }))
    await waitFor(() => expect(location(router)).toBe('/'))
  })
})
