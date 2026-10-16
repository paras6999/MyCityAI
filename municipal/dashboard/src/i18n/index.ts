import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'

import en from './en.json'
import mr from './mr.json'

export const LANGUAGES = ['en', 'mr'] as const
export type Language = (typeof LANGUAGES)[number]

const STORAGE_KEY = 'mycityai.dashboard.language'

function savedLanguage(): Language {
  try {
    const value = localStorage.getItem(STORAGE_KEY)
    return value === 'mr' ? 'mr' : 'en'
  } catch {
    return 'en'
  }
}

i18n.use(initReactI18next).init({
  resources: { en: { translation: en }, mr: { translation: mr } },
  lng: savedLanguage(),
  fallbackLng: 'en',
  interpolation: { escapeValue: false },
})

document.documentElement.lang = i18n.language
i18n.on('languageChanged', (language) => {
  document.documentElement.lang = language
  try {
    localStorage.setItem(STORAGE_KEY, language)
  } catch {
    // private window: the choice just isn't remembered
  }
})

export default i18n
