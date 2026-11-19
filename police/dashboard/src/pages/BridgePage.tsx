import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, errorText, time, type BridgeMessage } from '../api'
import { useAuth } from '../auth'

function lastMonth(): string {
  const d = new Date()
  d.setDate(1)
  d.setMonth(d.getMonth() - 1)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}

/** Everything that left the police system, and the monthly anonymous statistics. */
export function BridgePage() {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const [period, setPeriod] = useState(lastMonth())
  const [drills, setDrills] = useState(false)
  const admin = user?.role === 'admin'
  const messages = useQuery({
    queryKey: ['bridge'],
    queryFn: async () => (await api.get<{ items: BridgeMessage[] }>('/bridge/messages')).data.items,
  })
  const preview = useQuery({
    queryKey: ['bridge', 'preview', period, drills],
    queryFn: async () => (await api.get('/bridge/stats-preview', { params: { period, include_simulated: drills } })).data,
    enabled: admin,
  })
  const send = useMutation({
    mutationFn: () => api.post<BridgeMessage>('/bridge/stats', { period, include_simulated: drills }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['bridge'] }),
    onError: (e) => window.alert(errorText(e)),
  })

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold">Municipal bridge</h1>
        <p className="mt-1 max-w-3xl text-sm text-muted">
          One-way, signed messages to the municipal system. Only places, times, types and counts — never images,
          video, faces, number plates or names.
        </p>
      </div>
      {admin && (
        <section className="space-y-2 rounded-xl border border-border bg-surface p-4">
          <h2 className="font-semibold">Monthly statistics (accident hotspots, congestion)</h2>
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <input type="month" value={period} onChange={(e) => e.target.value && setPeriod(e.target.value)}
              className="rounded-md border border-border bg-surface-2 px-2.5 py-1.5" />
            <label className="flex items-center gap-1.5 text-xs text-muted">
              <input type="checkbox" checked={drills} onChange={(e) => setDrills(e.target.checked)} /> include drills (demo only)
            </label>
            <button type="button" disabled={send.isPending} onClick={() => send.mutate()} className="rounded-md bg-primary px-3 py-1.5 text-xs font-semibold text-white">
              Send to municipality
            </button>
          </div>
          <pre className="max-h-64 overflow-auto rounded-md bg-surface-2 p-3 text-xs text-muted">
            {preview.data ? JSON.stringify(preview.data, null, 2) : 'Loading preview…'}
          </pre>
        </section>
      )}
      <section className="space-y-2">
        <h2 className="font-semibold">Sent messages</h2>
        {(messages.data ?? []).map((m) => (
          <details key={m.id} className="rounded-lg border border-border bg-surface p-3 text-sm">
            <summary className="cursor-pointer">
              <span className={m.ok ? 'text-ok' : 'text-alert-red'}>{m.ok ? '✓' : '✗'}</span> {m.kind} · {String(m.payload.type ?? m.ref)} ·{' '}
              {time(m.created_at)} {m.error && <span className="text-alert-amber">· {m.error}</span>}
            </summary>
            <pre className="mt-2 overflow-auto text-xs text-muted">{JSON.stringify(m.payload, null, 2)}</pre>
          </details>
        ))}
        {messages.data?.length === 0 && <p className="text-sm text-muted">Nothing sent yet.</p>}
      </section>
    </div>
  )
}
