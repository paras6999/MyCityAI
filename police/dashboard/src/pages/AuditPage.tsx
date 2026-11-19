import { useMutation, useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { api, time, type AuditEntry } from '../api'

/** Who did what: sign-ins, alert decisions, clip requests / approvals / views, closures, bridge. */
export function AuditPage() {
  const [page, setPage] = useState(1)
  const { data } = useQuery({
    queryKey: ['audit', page],
    queryFn: async () => (await api.get<{ items: AuditEntry[]; total: number }>('/audit-log', { params: { page } })).data,
  })
  const verify = useMutation({
    mutationFn: async () => (await api.get<{ ok: boolean; checked: number; first_bad_id: number | null }>('/audit-log/verify')).data,
  })
  const pages = data ? Math.max(1, Math.ceil(data.total / 50)) : 1

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Audit log</h1>
          <p className="mt-1 text-sm text-muted">Append-only; each entry carries the fingerprint of the one before it.</p>
        </div>
        <button type="button" onClick={() => verify.mutate()} className="rounded-md bg-surface-2 px-3 py-1.5 text-sm">
          Verify integrity
        </button>
      </div>
      {verify.data && (
        <p className={`rounded-md px-3 py-2 text-sm ${verify.data.ok ? 'bg-norec-bg text-norec' : 'bg-alert-red/20 text-red-300'}`}>
          {verify.data.ok
            ? `Intact: all ${verify.data.checked} entries match.`
            : `Tampering detected at entry #${verify.data.first_bad_id}.`}
        </p>
      )}
      <div className="overflow-x-auto rounded-xl border border-border bg-surface">
        <table className="w-full min-w-[720px] text-left text-sm">
          <thead>
            <tr className="border-b border-border text-xs text-muted">
              <th className="p-2.5">#</th><th className="p-2.5">Time</th><th className="p-2.5">Who</th>
              <th className="p-2.5">Action</th><th className="p-2.5">Record</th><th className="p-2.5">Details</th>
            </tr>
          </thead>
          <tbody>
            {(data?.items ?? []).map((e) => (
              <tr key={e.id} className="border-b border-border align-top last:border-0">
                <td className="p-2.5 text-xs text-muted">{e.id}</td>
                <td className="whitespace-nowrap p-2.5 text-xs">{time(e.at)}</td>
                <td className="p-2.5">{e.actor_name ?? 'system'}<div className="text-xs text-muted">{e.actor_role}</div></td>
                <td className="p-2.5"><code className="text-xs">{e.action}</code></td>
                <td className="p-2.5 text-xs">{e.entity ?? '—'}</td>
                <td className="p-2.5 text-xs text-muted">{e.details ? JSON.stringify(e.details) : ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {pages > 1 && (
        <div className="flex items-center justify-end gap-2 text-sm">
          <button type="button" disabled={page <= 1} onClick={() => setPage(page - 1)} className="rounded-md bg-surface-2 px-2.5 py-1 disabled:opacity-50">Previous</button>
          <span className="text-muted">Page {page} of {pages}</span>
          <button type="button" disabled={page >= pages} onClick={() => setPage(page + 1)} className="rounded-md bg-surface-2 px-2.5 py-1 disabled:opacity-50">Next</button>
        </div>
      )}
    </div>
  )
}
