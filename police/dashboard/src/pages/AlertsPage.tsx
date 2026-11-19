import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { ALERT_LABEL, ALERT_TONE, api, errorText, time, type Alert } from '../api'
import { useAuth } from '../auth'

const FILTERS = [
  ['new,acknowledged', 'Open'],
  ['dispatched', 'Dispatched'],
  ['dismissed', 'Dismissed'],
  ['', 'All'],
] as const

export function AlertsPage() {
  const [status, setStatus] = useState<string>('new,acknowledged')
  const { data, isError } = useQuery({
    queryKey: ['alerts', status],
    queryFn: async () =>
      (await api.get<{ items: Alert[]; total: number }>('/alerts', { params: status ? { status } : {} })).data,
    refetchInterval: 15000,
  })

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Alerts</h1>
          <p className="mt-1 text-sm text-muted">Text alerts from the cameras. The video of an alert stays in memory for a short time only.</p>
        </div>
        <div className="flex gap-1">
          {FILTERS.map(([value, label]) => (
            <button
              key={label}
              type="button"
              onClick={() => setStatus(value)}
              className={`rounded-md px-3 py-1.5 text-xs ${status === value ? 'bg-primary text-white' : 'bg-surface-2 text-muted'}`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      {isError && <p className="text-sm text-red-300">Could not load alerts.</p>}
      <div className="space-y-3">
        {(data?.items ?? []).map((a) => (
          <AlertCard key={a.id} alert={a} />
        ))}
        {data && data.items.length === 0 && <p className="text-sm text-muted">No alerts here.</p>}
      </div>
    </div>
  )
}

function AlertCard({ alert }: { alert: Alert }) {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const [panel, setPanel] = useState<'evidence' | 'close' | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const supervisor = user?.role === 'supervisor' || user?.role === 'admin'
  const open = alert.status !== 'dismissed'
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['alerts'] })

  const act = useMutation({
    mutationFn: (action: string) => api.patch(`/alerts/${alert.id}`, { action }),
    onSuccess: refresh,
    onError: (e) => setMessage(errorText(e)),
  })
  const evidence = useMutation({
    mutationFn: (reason: string) => api.post(`/alerts/${alert.id}/evidence-request`, { reason }),
    onSuccess: () => {
      setPanel(null)
      setMessage('Clip requested — waiting for a supervisor')
      refresh()
    },
    onError: (e) => setMessage(errorText(e)),
  })
  const close = useMutation({
    mutationFn: (body: { hours: number; diversion: string; reason: string }) =>
      api.post(`/alerts/${alert.id}/close-road`, body),
    onSuccess: (r) => {
      setPanel(null)
      setMessage(r.data.bridge_status === 'sent' ? 'Road closed — citizens are being informed by the municipality' : 'Road closed, but the municipality could not be reached (see Municipal bridge)')
      refresh()
      queryClient.invalidateQueries({ queryKey: ['closures'] })
    },
    onError: (e) => setMessage(errorText(e)),
  })

  function submitEvidence(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    evidence.mutate(String(new FormData(event.currentTarget).get('reason')).trim())
  }
  function submitClose(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const f = new FormData(event.currentTarget)
    close.mutate({ hours: Number(f.get('hours')), diversion: String(f.get('diversion')).trim(), reason: String(f.get('reason')) })
  }

  const button = 'rounded-md px-2.5 py-1 text-xs font-semibold disabled:opacity-50'
  const input = 'rounded-md border border-border bg-surface-2 px-2.5 py-1.5 text-sm'
  return (
    <article className="rounded-xl border border-border bg-surface p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <span className={`mt-1 h-2.5 w-2.5 shrink-0 rounded-full ${ALERT_TONE[alert.type]}`} aria-hidden />
          <div>
            <div className="font-semibold">
              {ALERT_LABEL[alert.type]} · {alert.location.area}
              {alert.simulated && <span className="ml-2 rounded bg-surface-2 px-1.5 py-0.5 text-[10px] text-muted">DRILL</span>}
            </div>
            <div className="text-xs text-muted">
              #{alert.id} · {alert.camera_id} · {time(alert.created_at)} · confidence {Math.round(alert.confidence * 100)}%
              {alert.details?.vehicles != null && ` · ${alert.details.vehicles} vehicles`}
              {alert.details?.people != null && ` · ${alert.details.people} people`}
            </div>
            <div className="mt-1 text-xs text-muted">
              Status <b className="text-text">{alert.status}</b> · evidence <b className="text-text">{alert.evidence}</b>
              {alert.evidence_in_memory && alert.evidence === 'none' && ' (video still in memory)'}
              {alert.handled_by && ` · by ${alert.handled_by.name}`}
            </div>
          </div>
        </div>
        {open && (
          <div className="flex flex-wrap gap-1.5">
            {alert.status === 'new' && (
              <button type="button" className={`${button} bg-surface-2`} onClick={() => act.mutate('acknowledge')}>Acknowledge</button>
            )}
            {alert.status !== 'dispatched' && (
              <button type="button" className={`${button} bg-surface-2`} onClick={() => act.mutate('dispatch')}>Unit dispatched</button>
            )}
            {alert.evidence === 'none' && alert.evidence_in_memory && (
              <button type="button" className={`${button} bg-surface-2`} onClick={() => setPanel(panel === 'evidence' ? null : 'evidence')}>Request clip</button>
            )}
            {supervisor && (
              <button type="button" className={`${button} bg-alert-red text-white`} onClick={() => setPanel(panel === 'close' ? null : 'close')}>Close road</button>
            )}
            <button type="button" className={`${button} text-muted`} onClick={() => act.mutate('dismiss')}>Dismiss</button>
          </div>
        )}
      </div>
      {panel === 'evidence' && (
        <form onSubmit={submitEvidence} className="mt-3 flex flex-wrap gap-2">
          <input name="reason" required minLength={5} placeholder="Why is this clip needed? e.g. collision, FIR likely" className={`${input} min-w-64 flex-1`} />
          <button type="submit" disabled={evidence.isPending} className={`${button} bg-primary text-white`}>Send to supervisor</button>
        </form>
      )}
      {panel === 'close' && (
        <form onSubmit={submitClose} className="mt-3 flex flex-wrap items-end gap-2">
          <label className="text-xs text-muted">Reason
            <select name="reason" defaultValue={alert.type === 'accident' ? 'accident' : 'other'} className={`${input} mt-1 block`}>
              <option value="accident">Accident</option><option value="event">Event</option>
              <option value="construction">Construction</option><option value="flooding">Flooding</option><option value="other">Other</option>
            </select>
          </label>
          <label className="text-xs text-muted">For (hours)
            <input name="hours" type="number" min={0.5} max={72} step={0.5} defaultValue={2} className={`${input} mt-1 block w-24`} />
          </label>
          <label className="min-w-64 flex-1 text-xs text-muted">Diversion
            <input name="diversion" maxLength={200} placeholder="e.g. Use the Murgud road" className={`${input} mt-1 block w-full`} />
          </label>
          <button type="submit" disabled={close.isPending} className={`${button} bg-alert-red text-white`}>Close road & inform municipality</button>
        </form>
      )}
      {message && <p className="mt-2 text-xs text-muted">{message}</p>}
    </article>
  )
}
