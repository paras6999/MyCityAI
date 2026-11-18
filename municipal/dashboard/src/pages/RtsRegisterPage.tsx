import { useMutation, useQuery } from '@tanstack/react-query'
import { Download } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { downloadRtsCsv, getRtsRegister } from '../api/reports'
import { Section } from '../components/summary/Section'
import { formatDateTime, formatPercent } from '../lib/format'

function thisMonth(): string {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`
}

/**
 * Monthly Right to Public Services register (API.md §6.17): every complaint received in the
 * month against its time limit, with appeals — for RTS reporting and the audit.
 */
export function RtsRegisterPage() {
  const { t } = useTranslation()
  const [month, setMonth] = useState(thisMonth())
  const data = useQuery({ queryKey: ['rts', month], queryFn: () => getRtsRegister(month) })
  const csv = useMutation({ mutationFn: () => downloadRtsCsv(month) })

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">{t('nav.rtsRegister')}</h1>
          <p className="mt-1 max-w-3xl text-sm text-muted">{t('rts.subtitle')}</p>
        </div>
        <div className="flex items-end gap-2 print:hidden">
          <label className="text-xs text-muted">
            {t('rts.month')}
            <input
              type="month"
              value={month}
              onChange={(e) => e.target.value && setMonth(e.target.value)}
              className="mt-1 block rounded-md border border-border bg-surface px-2.5 py-1.5 text-sm"
            />
          </label>
          <button
            type="button"
            onClick={() => csv.mutate()}
            disabled={csv.isPending}
            className="flex items-center gap-1.5 rounded-md bg-primary px-3 py-1.5 text-sm font-semibold text-white hover:bg-primary-dark disabled:opacity-60"
          >
            <Download size={16} aria-hidden />
            {t('rts.csv')}
          </button>
        </div>
      </div>

      {data.isError && <p className="rounded-lg bg-danger-bg px-4 py-3 text-sm text-danger">{t('overview.loadError')}</p>}

      <Section title={t('rts.summary')}>
        {!data.data ? (
          <p className="py-6 text-center text-sm text-muted">{t('common.loading')}</p>
        ) : data.data.summary.length === 0 ? (
          <p className="py-6 text-center text-sm text-muted">{t('rts.empty')}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead>
                <tr className="border-b border-border text-xs font-semibold text-muted">
                  <th className="py-2 pr-3">{t('rts.col.department')}</th>
                  <th className="py-2 pr-3">{t('rts.col.received')}</th>
                  <th className="py-2 pr-3">{t('rts.col.inTime')}</th>
                  <th className="py-2 pr-3">{t('rts.col.late')}</th>
                  <th className="py-2 pr-3">{t('rts.col.pending')}</th>
                  <th className="py-2 pr-3">{t('rts.col.pendingLate')}</th>
                  <th className="py-2 pr-3">{t('rts.col.rejected')}</th>
                  <th className="py-2 pr-3">{t('rts.col.appeals')}</th>
                  <th className="py-2">{t('rts.col.rate')}</th>
                </tr>
              </thead>
              <tbody>
                {data.data.summary.map((s) => (
                  <tr key={s.department} className="border-b border-neutral-bg last:border-0">
                    <td className="py-2 pr-3 font-medium">{t(`departments.${s.department}`)}</td>
                    <td className="py-2 pr-3">{s.received}</td>
                    <td className="py-2 pr-3 text-success">{s.disposed_in_time}</td>
                    <td className={`py-2 pr-3 ${s.disposed_late ? 'font-semibold text-danger' : ''}`}>{s.disposed_late}</td>
                    <td className="py-2 pr-3">{s.pending_in_time}</td>
                    <td className={`py-2 pr-3 ${s.pending_late ? 'font-semibold text-danger' : ''}`}>{s.pending_late}</td>
                    <td className="py-2 pr-3">{s.rejected}</td>
                    <td className="py-2 pr-3 text-xs">
                      {t('rts.appealsCell', { first: s.first_appeals, second: s.second_appeals, accepted: s.appeals_accepted })}
                    </td>
                    <td className="py-2 font-semibold">{s.in_time_rate == null ? '—' : formatPercent(s.in_time_rate)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>

      <Section title={t('rts.register', { count: data.data?.items.length ?? 0 })}>
        {data.data && data.data.items.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[980px] text-left text-xs">
              <thead>
                <tr className="border-b border-border font-semibold text-muted">
                  <th className="py-2 pr-2">{t('rts.col.code')}</th>
                  <th className="py-2 pr-2">{t('rts.col.receivedAt')}</th>
                  <th className="py-2 pr-2">{t('rts.col.service')}</th>
                  <th className="py-2 pr-2">{t('rts.col.officer')}</th>
                  <th className="py-2 pr-2">{t('rts.col.limit')}</th>
                  <th className="py-2 pr-2">{t('rts.col.outcome')}</th>
                  <th className="py-2 pr-2">{t('rts.col.disposedAt')}</th>
                  <th className="py-2 pr-2">{t('rts.col.withinLimit')}</th>
                  <th className="py-2 pr-2">{t('rts.col.delay')}</th>
                  <th className="py-2">{t('rts.col.appeal')}</th>
                </tr>
              </thead>
              <tbody>
                {data.data.items.map((r) => (
                  <tr key={r.code} className="border-b border-neutral-bg last:border-0">
                    <td className="py-1.5 pr-2 font-medium">{r.code}</td>
                    <td className="whitespace-nowrap py-1.5 pr-2">{formatDateTime(r.received_at)}</td>
                    <td className="py-1.5 pr-2">{t(`category.${r.category}`)}</td>
                    <td className="py-1.5 pr-2">{r.designated_officer ?? t(`departments.${r.department}`)}</td>
                    <td className="py-1.5 pr-2">{r.time_limit_hours} h</td>
                    <td className="py-1.5 pr-2">{t(`rts.outcome.${r.outcome}`)}</td>
                    <td className="whitespace-nowrap py-1.5 pr-2">{r.disposed_at ? formatDateTime(r.disposed_at) : '—'}</td>
                    <td className={`py-1.5 pr-2 font-semibold ${r.within_time_limit ? 'text-success' : 'text-danger'}`}>
                      {r.within_time_limit ? t('rts.yes') : t('rts.no')}
                    </td>
                    <td className="py-1.5 pr-2">{r.delay_hours ? `${r.delay_hours} h` : '—'}</td>
                    <td className="py-1.5">
                      {r.appeal_level ? t('rts.appealLevel', { level: r.appeal_level }) : '—'}
                      {r.appeal_decision ? ` · ${t(`review.decision.${r.appeal_decision}`)}` : ''}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>
    </div>
  )
}
