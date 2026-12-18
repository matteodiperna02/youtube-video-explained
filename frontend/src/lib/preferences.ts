/**
 * Display preferences, kept in this browser (localStorage): theme, interface language,
 * collapsed sidebar. The theme is applied before React starts by the inline script in
 * index.html, which reads the same keys: keep the two in step.
 */
import { useSyncExternalStore } from 'react'

export type Theme = 'light' | 'dark' | 'system'
export type Language = 'en' | 'it'

export const LANGUAGES: Record<Language, string> = { en: 'English', it: 'Italiano' }

const KEYS = { theme: 'yve.theme', language: 'yve.lang', sidebar: 'yve.sidebar' } as const

export interface Preferences {
  theme: Theme
  language: Language
  sidebarCollapsed: boolean
}

function read(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null // storage disabled: defaults
  }
}

function write(key: string, value: string | null) {
  try {
    if (value === null) localStorage.removeItem(key)
    else localStorage.setItem(key, value)
  } catch {
    // storage disabled: the choice lasts until the page is reloaded
  }
}

/** Browser language first, then English (same rule as the old server-side pages). */
export function browserLanguage(
  languages: readonly string[] = navigator.languages ?? [],
): Language {
  for (const tag of languages) {
    const code = tag.slice(0, 2).toLowerCase()
    if (code === 'it' || code === 'en') return code
  }
  return 'en'
}

function load(): Preferences {
  const theme = read(KEYS.theme)
  const language = read(KEYS.language)
  return {
    theme: theme === 'light' || theme === 'dark' ? theme : 'system',
    language: language === 'it' || language === 'en' ? language : browserLanguage(),
    sidebarCollapsed: read(KEYS.sidebar) === 'collapsed',
  }
}

let current = load()
const listeners = new Set<() => void>()

const darkQuery =
  typeof window !== 'undefined' && window.matchMedia
    ? window.matchMedia('(prefers-color-scheme: dark)')
    : null

export function isDark(theme: Theme): boolean {
  return theme === 'dark' || (theme === 'system' && (darkQuery?.matches ?? false))
}

export function applyToDocument(prefs: Preferences = current) {
  const root = document.documentElement
  root.classList.toggle('dark', isDark(prefs.theme))
  root.lang = prefs.language
}

darkQuery?.addEventListener('change', () => {
  if (current.theme === 'system') {
    applyToDocument()
    listeners.forEach((l) => l())
  }
})

export function setPreferences(change: Partial<Preferences>) {
  current = { ...current, ...change }
  if (change.theme !== undefined) write(KEYS.theme, change.theme === 'system' ? null : change.theme)
  if (change.language !== undefined) write(KEYS.language, change.language)
  if (change.sidebarCollapsed !== undefined)
    write(KEYS.sidebar, change.sidebarCollapsed ? 'collapsed' : null)
  applyToDocument()
  listeners.forEach((l) => l())
}

export function getPreferences(): Preferences {
  return current
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function usePreferences(): Preferences {
  return useSyncExternalStore(subscribe, getPreferences, getPreferences)
}

/** For tests: read the storage again. */
export function reloadPreferences() {
  current = load()
}
