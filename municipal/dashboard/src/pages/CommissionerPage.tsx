import { useQuery } from '@tanstack/react-query'
import { lazy, Suspense, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'

import { listComplaints } from '../api/complaints'
import { getDepartmentSummary, getKpis, getPublicStats, getWardSummary } from '../api/summary'
import { ExportButtons } from '../components/ExportButtons'
import { PriorityBadge } from '../components/PriorityBadge'
import { SlaLabel } from '../components/SlaLabel'
import { DepartmentTable } from '../components/summary/DepartmentTable'
import { KpiCards } from '../components/summary/KpiCards'
import { MonthlyChart } from '../components/summary/MonthlyChart'
import { Section } from '../components/summary/Section'
import { LeaveRequestsCard } from '../components/LeaveRequestsCard'
import { useCity } from '../hooks/useCity'
import { useWards } from '../hooks/useWards'
import { formatDateTime, formatPercent, wardLabel } from '../lib/format'

// The map library is large; load it only when this page opens.
const WardHeatmap = lazy(() =>
  import('../components/summary/WardHeatmap').then((m) => ({ default: m.WardHeatmap })),
)

const BASE = '/admin'
const MONTHS = 6
const TOP = 5

function Loading() {
  const { t } = useTranslation()
  return <p className="py-6 text-center text-sm text-muted">{t('common.loading')}</p>
}

/**
 * Commissioner (admin role): one city-wide page — KPIs, what needs attention (overdue by
 * prabhag and department, oldest overdue complaints), the monthly trend, the ward map and the
 * department ranking. Printable as a report; the complaint list downloads as Excel.
 * Uses only existing endpoints (API.md §6.2, §6.8, §8).
 */
export function CommissionerPage() {
  const { t } = useTranslation()
  const { name: cityName, city } = useCity()
  const navigate = useNavigate()
  const { byId: wardsById } = useWards()
  // When the page was opened: the "report generated" time and the current month for the trend.
  const [openedAt] = useState(() => new Date().toISOString())

  const kpis = useQuery({ queryKey: ['summary', 'kpis'], queryFn: () => getKpis() })
  const wards = useQuery({ queryKey: ['summary', 'wards'], queryFn: getWardSummary })
  const departments = useQuery({ queryKey: ['summary', 'departments'], queryFn: () => getDepartmentSummary() })
  const stats = useQuery({ queryKey: ['stats', 'public', 'current'], queryFn: () => getPublicStats() })
  const overdue = useQuery({
    queryKey: ['complaints', 'commissioner-overdue'],
    queryFn: () => listComplaints({ sla: 'overdue', sort: 'sla_due_at', page_size: 8 }),
  })

  const slowWards = [...(wards.data ?? [])]
    .filter((w) => w.overdue > 0)
    .sort((a, b) => b.overdue - a.overdue || b.pending - a.pending)
    .slice(0, TOP)
  const slowDepartments = [...(departments.data ?? [])]
    .filter((d) => d.overdue > 0)
    .sort((a, b) => b.overdue - a.overdue || b.open - a.open)
    .slice(0, TOP)
  const thisMonth = openedAt.slice(0, 7)
  const monthly = (stats.data?.monthly ?? []).filter((m) => m.month <= thisMonth).slice(-MONTHS)

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">{t('comm.title')}</h1>
          <p className="mt-1 text-sm text-muted">{t('comm.subtitle', { city: cityName })}</p>
          <p className="mt-1 hidden text-xs text-muted print:block">
            {t('comm.generated', { time: formatDateTime(openedAt) })}
          </p>
        </div>
        <ExportButtons prefix="city_complaints" />
      </div>

      <div className="print:hidden">
        <LeaveRequestsCard />
      </div>

      {kpis.isError ? (
        <p className="rounded-lg bg-danger-bg px-4 py-3 text-sm text-danger">{t('overview.loadError')}</p>
      ) : kpis.data ? (
        <KpiCards kpis={kpis.data} queuePath={`${BASE}/complaints`} escalationsPath={`${BASE}/escalations`} />
      ) : (
        <Loading />
      )}

      <div className="grid gap-4 lg:grid-cols-3 print:grid-cols-3">
        <Section title={t('comm.slowWards')} link={`${BASE}/wards`} linkLabel={t('overview.viewAll')}>
          {!wards.data ? (
            <Loading />
          ) : slowWards.length === 0 ? (
            <p className="py-6 text-center text-sm text-success">{t('comm.noOverdue')}</p>
          ) : (
            <ul className="divide-y divide-neutral-bg text-sm">
              {slowWards.map((w) => {
                const ward = wardsById.get(w.ward_id)
                return (
                  <li key={w.ward_id} className="flex items-center justify-between gap-3 py-2">
                    <Link
                      to={`${BASE}/complaints?ward_id=${w.ward_id}&sla=overdue`}
                      className="min-w-0 truncate font-medium hover:text-primary"
                    >
                      {ward ? wardLabel(ward) : t('overview.wardLabel', { number: w.number, name: w.name })}
                    </Link>
                    <span className="shrink-0 text-xs">
                      <span className="font-semibold text-danger">{t('comm.overdueCount', { count: w.overdue })}</span>
                      <span className="text-muted"> · {formatPercent(w.resolution_rate)}</span>
                    </span>
                  </li>
                )
              })}
            </ul>
          )}
        </Section>

        <Section title={t('comm.slowDepartments')} link={`${BASE}/departments`} linkLabel={t('overview.viewAll')}>
          {!departments.data ? (
            <Loading />
          ) : slowDepartments.length === 0 ? (
            <p className="py-6 text-center text-sm text-success">{t('comm.noOverdue')}</p>
          ) : (
            <ul className="divide-y divide-neutral-bg text-sm">
              {slowDepartments.map((d) => (
                <li key={d.department} className="flex items-center justify-between gap-3 py-2">
                  <span className="font-medium">{t(`departments.${d.department}`)}</span>
                  <span className="shrink-0 text-xs">
                    <span className="font-semibold text-danger">{t('comm.overdueCount', { count: d.overdue })}</span>
                    <span className="text-muted"> · {t('comm.openCount', { count: d.open })}</span>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Section>

        <Section title={t('comm.trend', { count: MONTHS })}>
          {stats.data ? monthly.length ? <MonthlyChart monthly={monthly} /> : <p className="py-6 text-center text-sm text-muted">{t('overview.noData')}</p> : <Loading />}
        </Section>
      </div>

      <Section
        title={t('comm.oldestOverdue')}
        link={`${BASE}/complaints?sla=overdue&sort=sla_due_at`}
        linkLabel={t('overview.viewAll')}
      >
        {!overdue.data ? (
          <Loading />
        ) : overdue.data.items.length === 0 ? (
          <p className="py-6 text-center text-sm text-success">{t('comm.noOverdue')}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-left text-sm">
              <thead>
                <tr className="border-b border-border text-xs font-semibold text-muted">
                  <th className="py-2 pr-3">{t('queue.col.code')}</th>
                  <th className="py-2 pr-3">{t('queue.col.issue')}</th>
                  <th className="py-2 pr-3">{t('queue.col.ward')}</th>
                  <th className="py-2 pr-3">{t('overview.col.department')}</th>
                  <th className="py-2 pr-3">{t('queue.col.priority')}</th>
                  <th className="py-2">{t('queue.col.sla')}</th>
                </tr>
              </thead>
              <tbody>
                {overdue.data.items.map((c) => {
                  const ward = c.location.ward_id ? wardsById.get(c.location.ward_id) : undefined
                  return (
                    <tr
                      key={c.id}
                      onClick={() => navigate(`${BASE}/complaints/${c.id}`)}
                      className="cursor-pointer border-b border-neutral-bg last:border-0 hover:bg-bg"
                    >
                      <td className="py-2.5 pr-3 font-mono text-xs">{c.code}</td>
                      <td className="py-2.5 pr-3 font-medium">{t(`category.${c.category}`)}</td>
                      <td className="py-2.5 pr-3 text-muted">{ward ? wardLabel(ward) : '—'}</td>
                      <td className="py-2.5 pr-3 text-muted">{t(`departments.${c.department}`)}</td>
                      <td className="py-2.5 pr-3">
                        <PriorityBadge level={c.priority_level} score={c.priority_score} />
                      </td>
                      <td className="py-2.5">
                        <SlaLabel dueAt={c.sla_due_at} status={c.status} />
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Section>

      <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr] print:block print:space-y-4">
        <Section title={t('overview.heatmap')} subtitle={`${city?.wards_official ? `${t('overview.heatmapOfficial')} ` : ''}${t('overview.heatmapHint')}`}
        >
          {wards.data ? (
            <Suspense fallback={<Loading />}>
              <WardHeatmap
                wards={wards.data}
                onSelect={(w) => navigate(`${BASE}/complaints?ward_id=${w.ward_id}`)}
              />
            </Suspense>
          ) : (
            <Loading />
          )}
        </Section>
        <Section title={t('overview.departmentRanking')} subtitle={t('overview.rankingHint')}>
          {departments.data ? <DepartmentTable items={departments.data} ranked /> : <Loading />}
        </Section>
      </div>
    </div>
  )
}
