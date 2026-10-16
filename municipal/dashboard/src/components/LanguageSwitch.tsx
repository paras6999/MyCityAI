import { Languages } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { LANGUAGES } from '../i18n'

/** English / मराठी toggle; the choice is remembered in this browser. */
export function LanguageSwitch({ className = '' }: { className?: string }) {
  const { t, i18n } = useTranslation()
  return (
    <label className={`flex items-center gap-1.5 text-xs text-muted print:hidden ${className}`}>
      <Languages size={15} aria-hidden />
      <span className="sr-only">{t('lang.label')}</span>
      <select
        value={i18n.resolvedLanguage}
        onChange={(event) => i18n.changeLanguage(event.target.value)}
        className="rounded-md border border-border bg-surface px-1.5 py-1 text-xs text-text outline-none focus:border-primary"
      >
        {LANGUAGES.map((language) => (
          <option key={language} value={language}>
            {t(`lang.${language}`)}
          </option>
        ))}
      </select>
    </label>
  )
}
