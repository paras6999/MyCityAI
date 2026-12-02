import i18n from '../i18n'

// Date and time helpers. Times are shown in the browser's time zone (Asia/Kolkata for users in India).

const dateTimeFormats = new Map<string, Intl.DateTimeFormat>()

/** Locale for dates in the dashboard language; Marathi keeps 0-9 digits like the rest of the UI. */
export function dateLocale(): string {
  return i18n.language === 'mr' ? 'mr-IN-u-nu-latn' : 'en-IN'
}

export function formatDateTime(iso: string): string {
  const locale = dateLocale()
  let format = dateTimeFormats.get(locale)
  if (!format) {
    format = new Intl.DateTimeFormat(locale, { day: '2-digit', month: 'short', hour: 'numeric', minute: '2-digit' })
    dateTimeFormats.set(locale, format)
  }
  return format.format(new Date(iso))
}

const dateFormats = new Map<string, Intl.DateTimeFormat>()

/** "2026-12-10" (a calendar day, no time) → "10 Dec 2026" */
export function formatDay(day: string): string {
  const locale = dateLocale()
  let format = dateFormats.get(locale)
  if (!format) {
    format = new Intl.DateTimeFormat(locale, { day: 'numeric', month: 'short', year: 'numeric' })
    dateFormats.set(locale, format)
  }
  const [year, month, date] = day.split('-').map(Number)
  return format.format(new Date(year, month - 1, date))
}

/** "10 Dec 2026" or "10 Dec 2026 – 12 Dec 2026" */
export function formatDayRange(start: string, end: string): string {
  return start === end ? formatDay(start) : `${formatDay(start)} – ${formatDay(end)}`
}

/** Today's date in India as YYYY-MM-DD */
export function todayIst(): string {
  return new Date(Date.now() + 330 * 60_000).toISOString().slice(0, 10)
}

/** Hours left until the SLA deadline (negative when overdue). */
export function hoursUntil(iso: string, now: number = Date.now()): number {
  return (new Date(iso).getTime() - now) / 3_600_000
}

/** "3 h", "2 d 4 h", "45 min" */
export function formatDuration(hours: number): string {
  const totalMinutes = Math.round(Math.abs(hours) * 60)
  if (totalMinutes < 60) return `${totalMinutes} min`
  const totalHours = Math.floor(totalMinutes / 60)
  if (totalHours < 24) return `${totalHours} h`
  return `${Math.floor(totalHours / 24)} d ${totalHours % 24} h`
}

/** 0.863 → "86%" */
export function formatPercent(rate: number): string {
  return `${Math.round(rate * 100)}%`
}

/** Average resolution time, or "—" when there is no data yet. */
export function formatHours(hours: number | null): string {
  return hours === null ? '—' : formatDuration(hours)
}

export type Tone = 'success' | 'warning' | 'danger' | 'neutral'

/** Resolution rate colour: green ≥ 85%, amber ≥ 70%, red below, grey without data. */
export function rateTone(rate: number, total = 1): Tone {
  if (total === 0) return 'neutral'
  if (rate >= 0.85) return 'success'
  if (rate >= 0.7) return 'warning'
  return 'danger'
}

// Full class names so Tailwind finds them in the source.
export const TONE_TEXT: Record<Tone, string> = {
  success: 'text-success',
  warning: 'text-warning',
  danger: 'text-danger',
  neutral: 'text-neutral',
}
export const TONE_BAR: Record<Tone, string> = {
  success: 'bg-success',
  warning: 'bg-warning',
  danger: 'bg-danger',
  neutral: 'bg-faint',
}
/** Hex colours for the map (Leaflet cannot use CSS classes). */
export const TONE_HEX: Record<Tone, string> = {
  success: '#15803d',
  warning: '#d97706',
  danger: '#b91c1c',
  neutral: '#94a3b8',
}

/** "Prabhag 12 · Rajarampuri, Laxmipuri" — ward numbers alone mean little to people. */
export function wardLabel(ward: { name: string; areas?: string[] | null }): string {
  const name = wardName(ward.name)
  const areas = ward.areas?.slice(0, 2).join(', ')
  return areas ? `${name} · ${areas}` : name
}

/** "Prabhag 12" → "प्रभाग 12" in Marathi (the backend sends English ward names). */
export function wardName(name: string): string {
  return i18n.language === 'mr' ? name.replace(/^Prabhag (\d+)$/, 'प्रभाग $1') : name
}
