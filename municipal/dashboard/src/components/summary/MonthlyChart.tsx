import { useTranslation } from 'react-i18next'

import type { PublicStats } from '../../api/types'
import { dateLocale } from '../../lib/format'

/** Received vs resolved bars per month (API.md §8 `monthly`). */
export function MonthlyChart({ monthly }: { monthly: PublicStats['monthly'] }) {
  const { t } = useTranslation()
  const monthLabel = new Intl.DateTimeFormat(dateLocale(), { month: 'short' })
  const max = Math.max(1, ...monthly.map((m) => Math.max(m.received, m.resolved)))
  return (
    <div>
      <div className="flex h-48 items-end gap-1.5 sm:gap-3" role="img" aria-label={t('stats.monthlyLabel')}>
        {monthly.map((m) => (
          <div key={m.month} className="flex h-full min-w-0 flex-1 flex-col justify-end">
            <div className="flex h-full items-end justify-center gap-0.5">
              <div
                className="w-1/2 max-w-4 rounded-t bg-primary/70"
                style={{ height: `${(m.received / max) * 100}%` }}
                title={`${t('stats.received')}: ${m.received}`}
              />
              <div
                className="w-1/2 max-w-4 rounded-t bg-success"
                style={{ height: `${(m.resolved / max) * 100}%` }}
                title={`${t('stats.resolvedLabel')}: ${m.resolved}`}
              />
            </div>
            <div className="mt-1 truncate text-center text-[10px] text-muted">
              {monthLabel.format(new Date(`${m.month}-01T00:00:00`))}
            </div>
          </div>
        ))}
      </div>
      <div className="mt-3 flex gap-4 text-xs text-muted">
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-primary/70" aria-hidden />
          {t('stats.received')}
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-success" aria-hidden />
          {t('stats.resolvedLabel')}
        </span>
      </div>
    </div>
  )
}
