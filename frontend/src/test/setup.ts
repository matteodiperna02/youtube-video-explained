import '@testing-library/jest-dom/vitest'

import { cleanup } from '@testing-library/react'
import { afterAll, afterEach, beforeAll, beforeEach, vi } from 'vitest'

import i18n from '@/i18n'
import { reloadPreferences } from '@/lib/preferences'

import { server } from './server'

// What jsdom does not have.
if (!window.matchMedia) {
  window.matchMedia = (query: string) =>
    ({
      matches: false,
      media: query,
      onchange: null,
      addEventListener: () => {},
      removeEventListener: () => {},
      addListener: () => {},
      removeListener: () => {},
      dispatchEvent: () => false,
    }) as MediaQueryList
}
class Observer {
  observe() {}
  unobserve() {}
  disconnect() {}
  takeRecords() {
    return []
  }
}
globalThis.IntersectionObserver ??= Observer as unknown as typeof IntersectionObserver
globalThis.ResizeObserver ??= Observer as unknown as typeof ResizeObserver
Element.prototype.scrollIntoView ??= vi.fn()
Element.prototype.hasPointerCapture ??= () => false
Element.prototype.releasePointerCapture ??= () => {}
window.scrollTo = vi.fn() as typeof window.scrollTo

beforeAll(() => server.listen({ onUnhandledFrame: 'error' }))
beforeEach(async () => {
  localStorage.clear()
  localStorage.setItem('yve.lang', 'en')
  reloadPreferences()
  await i18n.changeLanguage('en')
  document.cookie = 'csrftoken=test-csrf-token; path=/'
})
afterEach(() => {
  cleanup()
  server.resetHandlers()
})
afterAll(() => server.close())
