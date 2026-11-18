import { Building2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

const SECTIONS = ['who', 'what', 'why', 'share', 'keep', 'security', 'rights', 'contact'] as const

/**
 * Public privacy notice (Digital Personal Data Protection Act 2023, docs/Compliance.md).
 * The municipal body is the data fiduciary; it must fill in its grievance officer before go-live.
 */
export function PrivacyPage() {
  const { t } = useTranslation()
  return (
    <div className="min-h-screen bg-bg">
      <header className="bg-navy text-white">
        <div className="mx-auto flex max-w-3xl items-center justify-between gap-3 px-4 py-4">
          <div className="flex items-center gap-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary">
              <Building2 size={20} aria-hidden />
            </span>
            <div className="font-bold">{t('app.name')}</div>
          </div>
          <Link to="/login" className="text-xs font-semibold text-sky-200 hover:text-white">
            {t('stats.staffLogin')}
          </Link>
        </div>
      </header>
      <main className="mx-auto max-w-3xl space-y-5 px-4 py-6">
        <div>
          <h1 className="text-2xl font-bold">{t('privacy.title')}</h1>
          <p className="mt-1 text-sm text-muted">{t('privacy.updated')}</p>
        </div>
        <p className="text-sm">{t('privacy.intro')}</p>
        {SECTIONS.map((key) => (
          <section key={key} className="rounded-xl border border-border bg-surface p-4">
            <h2 className="font-semibold">{t(`privacy.${key}.title`)}</h2>
            <p className="mt-1.5 whitespace-pre-line text-sm leading-relaxed text-muted">
              {t(`privacy.${key}.body`)}
            </p>
          </section>
        ))}
      </main>
    </div>
  )
}
