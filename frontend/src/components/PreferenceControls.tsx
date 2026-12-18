import { Moon, Sun } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { setLanguage } from '@/i18n'
import { type Language, LANGUAGES, isDark, setPreferences, usePreferences } from '@/lib/preferences'

/** Light / dark switch for visitors (the account menu has its own). */
export function ThemeToggle() {
  const { t } = useTranslation()
  const { theme } = usePreferences()
  const dark = isDark(theme)
  return (
    <Button
      variant="ghost"
      size="icon"
      aria-label={t('Dark mode')}
      aria-pressed={dark}
      onClick={() => setPreferences({ theme: dark ? 'light' : 'dark' })}
    >
      {dark ? <Sun /> : <Moon />}
    </Button>
  )
}

/** The other interface language, as a two-letter button. */
export function LanguageToggle() {
  const { language } = usePreferences()
  const other: Language = language === 'it' ? 'en' : 'it'
  return (
    <Button
      variant="ghost"
      size="icon"
      lang={other}
      aria-label={LANGUAGES[other]}
      className="text-xs font-semibold"
      onClick={() => setLanguage(other)}
    >
      {other.toUpperCase()}
    </Button>
  )
}
