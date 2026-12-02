import type { Language, LocalizedText } from '../api/types'

const LOCALES: Record<Language, string> = { en: 'en-IN', hi: 'hi-IN', mr: 'mr-IN' }

export function formatDate(iso: string, lang: Language): string {
  return new Date(iso).toLocaleDateString(LOCALES[lang], { day: 'numeric', month: 'short', year: 'numeric' })
}

export function formatDateTime(iso: string, lang: Language): string {
  return new Date(iso).toLocaleString(LOCALES[lang], {
    day: 'numeric',
    month: 'short',
    hour: 'numeric',
    minute: '2-digit',
  })
}

export function timeAgo(iso: string, lang: Language): string {
  const seconds = Math.round((new Date(iso).getTime() - Date.now()) / 1000)
  // Hermes on Android has no Intl.RelativeTimeFormat: show the date and time instead.
  if (typeof Intl.RelativeTimeFormat !== 'function') return formatDateTime(iso, lang)
  const rtf = new Intl.RelativeTimeFormat(LOCALES[lang], { numeric: 'auto' })
  const steps: [Intl.RelativeTimeFormatUnit, number][] = [
    ['day', 86400],
    ['hour', 3600],
    ['minute', 60],
  ]
  for (const [unit, size] of steps) {
    if (Math.abs(seconds) >= size) return rtf.format(Math.round(seconds / size), unit)
  }
  return rtf.format(0, 'second')
}

export function formatCoords(lat: number, lng: number): string {
  return `${lat.toFixed(5)}, ${lng.toFixed(5)}`
}

/** Address if there is one, else the ward name, else `fallback` ("Pinned on the map"): never raw coordinates. */
export function placeLabel(address: string | null, wardName: string | undefined, fallback: string): string {
  return address?.trim() || wardName || fallback
}

/** Announcement text in the citizen's language; falls back to English (always present, docs/API.md §3.9). */
export function localized(text: LocalizedText, lang: Language): string {
  return text[lang] || text.en
}
