import { Info, Menu } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, Outlet, ScrollRestoration, useLocation } from 'react-router'

import { useMe } from '@/api/queries'
import { Logo } from '@/components/Logo'
import { LanguageToggle, ThemeToggle } from '@/components/PreferenceControls'
import { SidebarContent } from '@/components/Sidebar'
import { UserMenu } from '@/components/UserMenu'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetDescription, SheetTitle } from '@/components/ui/sheet'
import { setPreferences, usePreferences } from '@/lib/preferences'
import { cn } from '@/lib/utils'

function Footer() {
  const { t } = useTranslation()
  return (
    <footer className="mt-auto border-t">
      <div className="mx-auto flex max-w-6xl flex-col gap-2 px-4 py-6 text-xs text-muted-foreground sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <p className="flex items-start gap-2">
          <Info className="mt-px size-3.5 shrink-0" aria-hidden />
          {t(
            "Summaries are written by an AI model from the video's subtitles: check the important details in the video.",
          )}
        </p>
        <a
          href="/docs"
          className="shrink-0 underline-offset-4 hover:text-foreground hover:underline"
        >
          API
        </a>
      </div>
    </footer>
  )
}

/** Moves the keyboard focus to the new page after a navigation (not on the first load),
 * so screen readers announce it and Tab starts from the content. */
function useFocusOnNavigate() {
  const { pathname } = useLocation()
  const main = useRef<HTMLElement>(null)
  const first = useRef(true)
  useEffect(() => {
    if (first.current) {
      first.current = false
      return
    }
    main.current?.focus({ preventScroll: true })
  }, [pathname])
  return main
}

export function AppShell() {
  const { t } = useTranslation()
  const me = useMe()
  const user = me.data ?? null
  const { sidebarCollapsed } = usePreferences()
  const [drawerOpen, setDrawerOpen] = useState(false)
  const main = useFocusOnNavigate()
  const { pathname } = useLocation()

  const content = (
    <main id="main" ref={main} tabIndex={-1} className="flex-1 outline-none">
      <Outlet />
    </main>
  )
  return (
    <div className="flex min-h-dvh flex-col">
      <ScrollRestoration />
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-primary px-3 py-2 text-primary-foreground focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        {t('Skip to content')}
      </a>

      <header className="sticky top-0 z-40 border-b bg-background/85 backdrop-blur supports-[backdrop-filter]:bg-background/70">
        <div className="flex h-14 items-center gap-2 px-3 sm:px-4">
          {user && (
            <Button
              variant="ghost"
              size="icon"
              className="md:hidden"
              aria-label={t('Open the menu')}
              aria-expanded={drawerOpen}
              aria-controls="drawer"
              onClick={() => setDrawerOpen(true)}
            >
              <Menu />
            </Button>
          )}
          <Link
            to="/"
            className="min-w-0 rounded-md text-[0.95rem] outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            <Logo />
          </Link>
          <div className="ml-auto flex items-center gap-1">
            {user ? (
              <UserMenu user={user} />
            ) : (
              !me.isPending && (
                <>
                  <ThemeToggle />
                  <LanguageToggle />
                  <Button
                    asChild
                    variant="ghost"
                    className={cn('hidden sm:inline-flex', pathname === '/login' && 'bg-muted')}
                  >
                    <Link to="/login">{t('Log in')}</Link>
                  </Button>
                  <Button asChild>
                    <Link to="/register">{t('Sign up')}</Link>
                  </Button>
                </>
              )
            )}
          </div>
        </div>
      </header>

      {/* The same tree with and without a user: only the sidebar comes and goes. If the
          page moved to another place in the tree, React would remount it at login and
          lose its navigation (e.g. the welcome message after signing up). */}
      <div className="flex flex-1">
        {user && (
          <aside
            aria-label={t('Sidebar')}
            className={cn(
              'sticky top-14 hidden h-[calc(100dvh-3.5rem)] shrink-0 border-r bg-sidebar transition-[width] duration-200 md:block',
              sidebarCollapsed ? 'w-[4.25rem]' : 'w-64',
            )}
          >
            <SidebarContent
              collapsed={sidebarCollapsed}
              onToggle={() => setPreferences({ sidebarCollapsed: !sidebarCollapsed })}
            />
          </aside>
        )}
        {user && (
          <Sheet open={drawerOpen} onOpenChange={setDrawerOpen}>
            <SheetContent
              id="drawer"
              side="left"
              className="w-72 bg-sidebar p-0 outline-none"
              // Focus on the drawer itself, not on its first button: no tooltip pops up
              // when it opens; Tab still reaches every link.
              onOpenAutoFocus={(e) => {
                e.preventDefault()
                ;(e.currentTarget as HTMLElement).focus()
              }}
            >
              <SheetTitle className="sr-only">{t('Sidebar')}</SheetTitle>
              <SheetDescription className="sr-only">{t('Main')}</SheetDescription>
              <div className="flex h-14 items-center border-b px-4">
                <Logo className="text-sm" />
              </div>
              <SidebarContent onNavigate={() => setDrawerOpen(false)} />
            </SheetContent>
          </Sheet>
        )}
        <div className="flex min-w-0 flex-1 flex-col">
          {content}
          <Footer />
        </div>
      </div>
    </div>
  )
}
