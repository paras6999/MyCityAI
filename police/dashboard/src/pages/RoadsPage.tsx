import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, errorText, time, type Closure } from '../api'
import { useAuth } from '../auth'

/** Roads closed by the control room; each one was sent to the municipality (emergency notice). */
export function RoadsPage() {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const supervisor = user?.role === 'supervisor' || user?.role === 'admin'
  const { data } = useQuery({
    queryKey: ['closures'],
    queryFn: async () => (await api.get<{ items: Closure[] }>('/road-closures')).data.items,
  })
  const reopen = useMutation({
    mutationFn: (id: number) => api.post(`/road-closures/${id}/reopen`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['closures'] }),
    onError: (e) => window.alert(errorText(e)),
  })

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold">Road closures</h1>
        <p className="mt-1 text-sm text-muted">
          Closing a road sends only the place, reason, time and diversion to the municipality, which warns citizens in
          the app. Reopening ends that warning.
        </p>
      </div>
      <div className="overflow-x-auto rounded-xl border border-border bg-surface">
        <table className="w-full min-w-[720px] text-left text-sm">
          <thead>
            <tr className="border-b border-border text-xs text-muted">
              <th className="p-3">Place</th><th className="p-3">Reason</th><th className="p-3">Until</th>
              <th className="p-3">Diversion</th><th className="p-3">Municipality</th><th className="p-3">Status</th><th className="p-3" />
            </tr>
          </thead>
          <tbody>
            {(data ?? []).map((c) => (
              <tr key={c.id} className="border-b border-border last:border-0">
                <td className="p-3 font-medium">{c.area}<div className="text-xs text-muted">{time(c.created_at)}</div></td>
                <td className="p-3">{c.reason}</td>
                <td className="p-3">{time(c.until)}</td>
                <td className="p-3 text-muted">{c.diversion ?? '—'}</td>
                <td className={`p-3 text-xs font-semibold ${c.bridge_status === 'sent' ? 'text-ok' : 'text-alert-amber'}`}>{c.bridge_status}</td>
                <td className="p-3">{c.status === 'active' ? <b className="text-alert-red">Closed</b> : `Reopened ${time(c.reopened_at)}`}</td>
                <td className="p-3">
                  {c.status === 'active' && supervisor && (
                    <button type="button" disabled={reopen.isPending} onClick={() => reopen.mutate(c.id)} className="rounded-md bg-surface-2 px-3 py-1 text-xs">Reopen</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {data?.length === 0 && <p className="p-4 text-sm text-muted">No roads closed. Close one from an alert.</p>}
      </div>
    </div>
  )
}
