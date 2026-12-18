import { ChevronDown, Languages, LogOut, Moon, Settings } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import type { User } from '@/api/client'
import { useLogout } from '@/api/queries'
import { UserAvatar } from '@/components/UserAvatar'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { setLanguage } from '@/i18n'
import { type Language, LANGUAGES, isDark, setPreferences, usePreferences } from '@/lib/preferences'
import { cn } from '@/lib/utils'

export function UserMenu({ user }: { user: User }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const logout = useLogout()
  const { theme, language } = usePreferences()
  const dark = isDark(theme)

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        className="flex items-center gap-1 rounded-full p-0.5 pr-1.5 transition-colors outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
        aria-label={t('Account menu')}
      >
        <UserAvatar user={user} />
        <ChevronDown className="size-3.5 text-muted-foreground" aria-hidden />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <DropdownMenuLabel className="flex items-center gap-3 py-2 font-normal">
          <UserAvatar user={user} className="size-10" />
          <span className="min-w-0">
            <span className="block text-xs text-muted-foreground">{t('Signed in as')}</span>
            <span className="block truncate font-medium text-foreground" title={user.email}>
              {user.email}
            </span>
          </span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <Link to="/settings">
            <Settings />
            {t('Settings')}
          </Link>
        </DropdownMenuItem>
        <DropdownMenuItem
          role="menuitemcheckbox"
          aria-checked={dark}
          onSelect={(event) => {
            event.preventDefault() // keep the menu open: the change is visible at once
            setPreferences({ theme: dark ? 'light' : 'dark' })
          }}
        >
          <Moon />
          <span className="flex-1">{t('Dark mode')}</span>
          <span
            aria-hidden
            className={cn(
              'relative h-5 w-9 rounded-full transition-colors',
              dark ? 'bg-primary' : 'bg-input',
            )}
          >
            <span
              className={cn(
                'absolute top-0.5 left-0.5 size-4 rounded-full bg-background shadow transition-transform',
                dark && 'translate-x-4',
              )}
            />
          </span>
        </DropdownMenuItem>
        <div className="flex items-center gap-2 px-2 py-1.5 text-sm">
          <Languages className="size-4 text-muted-foreground" aria-hidden />
          <span className="flex-1">{t('Language')}</span>
          <span className="flex rounded-md border p-0.5" role="group" aria-label={t('Language')}>
            {(Object.keys(LANGUAGES) as Language[]).map((code) => (
              <button
                key={code}
                type="button"
                lang={code}
                aria-label={LANGUAGES[code]}
                aria-pressed={code === language}
                onClick={() => setLanguage(code)}
                className={cn(
                  'rounded-sm px-2 py-0.5 text-xs font-semibold transition-colors',
                  code === language
                    ? 'bg-primary text-primary-foreground'
                    : 'text-muted-foreground hover:text-foreground',
                )}
              >
                {code.toUpperCase()}
              </button>
            ))}
          </span>
        </div>
        <DropdownMenuSeparator />
        <DropdownMenuItem
          onSelect={() =>
            logout.mutate(undefined, { onSettled: () => navigate('/', { replace: true }) })
          }
        >
          <LogOut />
          {t('Log out')}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
