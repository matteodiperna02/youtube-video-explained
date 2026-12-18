/**
 * Texts of the interface (English or Italian). The English text is the key, as in the
 * old server-side pages: `t("Log in")`; it.json maps it to Italian, and a missing
 * translation shows the English text, never a broken key (tests check none is missing).
 * Error messages from the API are already in the right language (Accept-Language).
 */
import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'

import { type Language, getPreferences, setPreferences } from '@/lib/preferences'

import it from './it.json'

void i18n.use(initReactI18next).init({
  resources: { it: { translation: it } },
  lng: getPreferences().language,
  fallbackLng: false,
  keySeparator: false,
  nsSeparator: false,
  returnEmptyString: false,
  interpolation: { escapeValue: false }, // React escapes
})

export default i18n

/** Changes the interface language: saved in this browser, applied at once. */
export function setLanguage(language: Language) {
  setPreferences({ language })
  void i18n.changeLanguage(language)
}
