import { useTranslation } from 'react-i18next'

import type { OfficerStats } from '../../api/types'
import { formatPercent } from '../../lib/format'

/**
 * Officer accountability (API.md §6.13): officers whose rejections are often overturned
 * come first. A high rejection rate alone is shown, not judged.
 */
export function OfficerTable({ items }: { items: OfficerStats[] }) {
  const { t } = useTranslation()
  if (items.length === 0) {
    return <p className="py-6 text-center text-sm text-muted">{t('overview.noData')}</p>
  }

  return (
    <div className="relative overflow-x-auto">
      <table className="w-full min-w-[640px] text-left text-sm">
        <thead>
          <tr className="border-b border-border text-xs font-semibold text-muted">
            <th className="py-2 pr-3">{t('officers.col.officer')}</th>
            <th className="py-2 pr-3">{t('overview.col.department')}</th>
            <th className="py-2 pr-3">{t('overview.col.resolved')}</th>
            <th className="py-2 pr-3">{t('officers.col.rejected')}</th>
            <th className="py-2 pr-3">{t('officers.col.rejectionRate')}</th>
            <th className="py-2 pr-3">{t('officers.col.appealed')}</th>
            <th className="py-2 pr-3">{t('officers.col.overturned')}</th>
            <th className="py-2">{t('officers.col.pending')}</th>
          </tr>
        </thead>
        <tbody>
          {items.map((o) => (
            <tr key={o.officer_id} className="border-b border-neutral-bg last:border-0">
              <td className="py-2.5 pr-3 font-medium">{o.name ?? '—'}</td>
              <td className="py-2.5 pr-3">{t(`departments.${o.department}`)}</td>
              <td className="py-2.5 pr-3">{o.resolved}</td>
              <td className="py-2.5 pr-3">{o.rejected}</td>
              <td className={`py-2.5 pr-3 ${o.rejection_rate >= 0.3 ? 'font-semibold text-warning' : ''}`}>
                {formatPercent(o.rejection_rate)}
              </td>
              <td className="py-2.5 pr-3">{o.appealed}</td>
              <td className={`py-2.5 pr-3 ${o.overturned ? 'font-semibold text-danger' : ''}`}>
                {o.overturned}
                {o.rejected > 0 && o.overturned > 0 && (
                  <span className="ml-1 text-xs font-normal text-muted">({formatPercent(o.overturn_rate)})</span>
                )}
              </td>
              <td className="py-2.5">{o.pending_reviews}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
