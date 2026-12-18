import { Loader2 } from 'lucide-react'
import { useState } from 'react'
import { Navigate, Outlet, useLocation, useSearchParams } from 'react-router'

import { useMe } from '@/api/queries'
import { safeNext } from '@/lib/safe-next'

export function PageSpinner() {
  return (
    <div className="flex min-h-[40vh] items-center justify-center" role="status" aria-live="polite">
      <Loader2 className="size-6 animate-spin text-muted-foreground" aria-hidden />
      <span className="sr-only">Loading…</span>
    </div>
  )
}

/** Private pages: without a session, the login page with `next` = where the user was. */
export function RequireAuth() {
  const me = useMe()
  const location = useLocation()
  if (me.isPending) return <PageSpinner />
  if (!me.data) {
    const next = location.pathname + location.search
    return <Navigate to={`/login?next=${encodeURIComponent(next)}`} replace />
  }
  return <Outlet />
}

/** Login and sign-up: a user already logged in when the page opens goes on to `next`
 * (only paths of this site). Decided once: after logging in here, the page itself
 * navigates (to `next`, or to the welcome message after signing up). */
export function GuestOnly() {
  const me = useMe()
  const [params] = useSearchParams()
  const [loggedInAtOpen, setLoggedInAtOpen] = useState<boolean | null>(null)
  // Set during render, once (React re-renders at once): later logins do not change it.
  if (!me.isPending && loggedInAtOpen === null) setLoggedInAtOpen(Boolean(me.data))
  if (loggedInAtOpen === null) return <PageSpinner />
  if (loggedInAtOpen) return <Navigate to={safeNext(params.get('next'))} replace />
  return <Outlet />
}
