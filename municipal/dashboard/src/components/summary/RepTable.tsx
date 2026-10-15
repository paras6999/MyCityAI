import { useTranslation } from 'react-i18next'

import type { RepStats } from '../../api/types'
import { useWards } from '../../hooks/useWards'
import { formatHours } from '../../lib/format'

/** Ward reps sharing an inbox (API.md §6.14): what each did and how fast they answered. */
export function RepTable({ items, showWard = false }: { items: RepStats[]; showWard?: boolean }) {
  const { t } = useTranslation()
  const { byId } = useWards()
  if (items.length === 0) {
    return <p className="py-6 text-center text-sm text-muted">{t('overview.noData')}</p>
  }

  return (
    <div className="relative max-h-[28rem] overflow-auto">
      <table className="w-full min-w-[680px] text-left text-sm">
        <thead className="sticky top-0 bg-surface">
          <tr className="border-b border-border text-xs font-semibold text-muted">
            <th className="py-2 pr-3">{t('reps.col.rep')}</th>
            {showWard && <th className="py-2 pr-3">{t('reps.col.ward')}</th>}
            <th className="py-2 pr-3">{t('reps.col.actions')}</th>
            <th className="py-2 pr-3">{t('reps.col.reminders')}</th>
            <th className="py-2 pr-3">{t('reps.col.toMayor')}</th>
            <th className="py-2 pr-3">{t('reps.col.reviews')}</th>
            <th className="py-2 pr-3">{t('reps.col.answered')}</th>
            <th className="py-2">{t('reps.col.response')}</th>
          </tr>
        </thead>
        <tbody>
          {items.map((r) => (
            <tr key={r.user_id} className="border-b border-neutral-bg last:border-0">
              <td className={`py-2.5 pr-3 font-medium ${r.actions ? '' : 'text-muted'}`}>{r.name ?? '—'}</td>
              {showWard && (
                <td className="py-2.5 pr-3 text-xs">{r.ward_id ? byId.get(r.ward_id)?.name ?? '—' : '—'}</td>
              )}
              <td className="py-2.5 pr-3">{r.actions}</td>
              <td className="py-2.5 pr-3">{r.reminders}</td>
              <td className="py-2.5 pr-3">{r.escalated_to_mayor}</td>
              <td className="py-2.5 pr-3">{r.reviews_decided}</td>
              <td className="py-2.5 pr-3">{r.escalations_answered}</td>
              <td className="whitespace-nowrap py-2.5 text-xs">{formatHours(r.avg_response_hours)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
