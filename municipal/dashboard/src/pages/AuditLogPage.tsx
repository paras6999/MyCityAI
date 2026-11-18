import { useMutation, useQuery } from '@tanstack/react-query'
import { Download, ShieldCheck, ShieldAlert } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { downloadAuditCsv, getAuditLog, verifyAuditLog, type AuditFilters } from '../api/audit'
import { Section } from '../components/summary/Section'
import { formatDateTime } from '../lib/format'

/**
 * Audit trail (API.md §6.15) for the commissioner / chief officer and the auditor: who did what,
 * when, from where. Rows can't be changed; "Verify" re-checks the hash chain.
 */
export function AuditLogPage() {
  const { t } = useTranslation()
  const [filters, setFilters] = useState<AuditFilters>({})
  const [page, setPage] = useState(1)

  const log = useQuery({
    queryKey: ['audit', filters, page],
    queryFn: () => getAuditLog(filters, page),
  })
  const verify = useMutation({ mutationFn: verifyAuditLog })
  const exportCsv = useMutation({ mutationFn: () => downloadAuditCsv(filters) })

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const value = (key: string) => String(form.get(key) ?? '').trim() || undefined
    setFilters({
      actor: value('actor'),
      action: value('action'),
      entity_id: value('entity_id'),
      since: value('since'),
      until: value('until'),
    })
    setPage(1)
  }

  const pages = log.data ? Math.max(1, Math.ceil(log.data.total / log.data.page_size)) : 1
  const input = 'rounded-md border border-border bg-surface px-2.5 py-1.5 text-sm'

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">{t('nav.auditTrail')}</h1>
          <p className="mt-1 max-w-3xl text-sm text-muted">{t('audit.subtitle')}</p>
        </div>
        <div className="flex flex-wrap gap-2 print:hidden">
          <button
            type="button"
            onClick={() => verify.mutate()}
            disabled={verify.isPending}
            className="flex items-center gap-1.5 rounded-md border border-border bg-surface px-3 py-1.5 text-sm font-semibold hover:bg-neutral-bg disabled:opacity-60"
          >
            <ShieldCheck size={16} aria-hidden />
            {verify.isPending ? t('audit.verifying') : t('audit.verify')}
          </button>
          <button
            type="button"
            onClick={() => exportCsv.mutate()}
            disabled={exportCsv.isPending}
            className="flex items-center gap-1.5 rounded-md bg-primary px-3 py-1.5 text-sm font-semibold text-white hover:bg-primary-dark disabled:opacity-60"
          >
            <Download size={16} aria-hidden />
            {t('audit.exportCsv')}
          </button>
        </div>
      </div>

      {verify.data && (
        <p
          role="status"
          className={`flex items-center gap-2 rounded-lg px-4 py-2.5 text-sm ${
            verify.data.ok ? 'bg-success-bg text-success' : 'bg-danger-bg text-danger'
          }`}
        >
          {verify.data.ok ? <ShieldCheck size={16} aria-hidden /> : <ShieldAlert size={16} aria-hidden />}
          {verify.data.ok
            ? t('audit.chainOk', { count: verify.data.checked })
            : t('audit.chainBroken', { id: verify.data.first_bad_id, count: verify.data.checked })}
        </p>
      )}

      <form onSubmit={onSubmit} className="flex flex-wrap items-end gap-2 print:hidden">
        <label className="text-xs text-muted">
          {t('audit.actor')}
          <input name="actor" placeholder="officer.roads" className={`mt-1 block w-40 ${input}`} />
        </label>
        <label className="text-xs text-muted">
          {t('audit.action')}
          <input name="action" placeholder="complaint.update" className={`mt-1 block w-44 ${input}`} />
        </label>
        <label className="text-xs text-muted">
          {t('audit.entity')}
          <input name="entity_id" placeholder="1302" className={`mt-1 block w-24 ${input}`} />
        </label>
        <label className="text-xs text-muted">
          {t('audit.since')}
          <input name="since" type="date" className={`mt-1 block ${input}`} />
        </label>
        <label className="text-xs text-muted">
          {t('audit.until')}
          <input name="until" type="date" className={`mt-1 block ${input}`} />
        </label>
        <button type="submit" className="rounded-md bg-navy px-3 py-1.5 text-sm font-semibold text-white">
          {t('audit.filter')}
        </button>
      </form>

      <Section title={t('audit.entries', { count: log.data?.total ?? 0 })}>
        {log.isError ? (
          <p className="py-6 text-center text-sm text-danger">{t('overview.loadError')}</p>
        ) : !log.data ? (
          <p className="py-6 text-center text-sm text-muted">{t('common.loading')}</p>
        ) : log.data.items.length === 0 ? (
          <p className="py-6 text-center text-sm text-muted">{t('audit.empty')}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-sm">
              <thead>
                <tr className="border-b border-border text-xs font-semibold text-muted">
                  <th className="py-2 pr-3">#</th>
                  <th className="py-2 pr-3">{t('audit.col.time')}</th>
                  <th className="py-2 pr-3">{t('audit.col.who')}</th>
                  <th className="py-2 pr-3">{t('audit.col.action')}</th>
                  <th className="py-2 pr-3">{t('audit.col.record')}</th>
                  <th className="py-2 pr-3">{t('audit.col.result')}</th>
                  <th className="py-2 pr-3">{t('audit.col.ip')}</th>
                  <th className="py-2">{t('audit.col.hash')}</th>
                </tr>
              </thead>
              <tbody>
                {log.data.items.map((e) => {
                  const refused = (e.status_code ?? 0) >= 400
                  return (
                    <tr key={e.id} className="border-b border-neutral-bg align-top last:border-0">
                      <td className="py-2 pr-3 text-xs text-muted">{e.id}</td>
                      <td className="whitespace-nowrap py-2 pr-3 text-xs">{formatDateTime(e.at)}</td>
                      <td className="py-2 pr-3">
                        <div className="font-medium">{e.actor_name ?? t('audit.system')}</div>
                        {e.actor_role && <div className="text-xs text-muted">{t(`roles.${e.actor_role}`)}</div>}
                      </td>
                      <td className="py-2 pr-3">
                        <code className="text-xs">{e.action}</code>
                        {e.details?.reason != null && (
                          <div className="text-xs text-muted">{String(e.details.reason)}</div>
                        )}
                      </td>
                      <td className="py-2 pr-3 text-xs">
                        {e.entity_type ? `${e.entity_type} ${e.entity_id}` : '—'}
                      </td>
                      <td className={`py-2 pr-3 text-xs font-semibold ${refused ? 'text-danger' : 'text-success'}`}>
                        {e.status_code ?? '—'}
                      </td>
                      <td className="py-2 pr-3 text-xs text-muted">{e.ip ?? '—'}</td>
                      <td className="py-2 font-mono text-[11px] text-muted" title={e.hash}>
                        {e.hash.slice(0, 10)}…
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
        {log.data && pages > 1 && (
          <div className="mt-3 flex items-center justify-end gap-2 text-sm print:hidden">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage(page - 1)}
              className="rounded-md border border-border px-2.5 py-1 disabled:opacity-50"
            >
              {t('audit.prev')}
            </button>
            <span className="text-muted">{t('audit.page', { page, pages })}</span>
            <button
              type="button"
              disabled={page >= pages}
              onClick={() => setPage(page + 1)}
              className="rounded-md border border-border px-2.5 py-1 disabled:opacity-50"
            >
              {t('audit.next')}
            </button>
          </div>
        )}
      </Section>
    </div>
  )
}
