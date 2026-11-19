import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { ALERT_LABEL, api, errorText, time, type Clip, type EvidenceRequest } from '../api'
import { useAuth } from '../auth'

/** Clip requests (operator) -> approve / reject (supervisor, not the requester) -> encrypted clip. */
export function EvidencePage() {
  const { user } = useAuth()
  const supervisor = user?.role === 'supervisor' || user?.role === 'admin'
  const requests = useQuery({
    queryKey: ['evidence', 'requests'],
    queryFn: async () => (await api.get<{ items: EvidenceRequest[] }>('/evidence-requests')).data.items,
    refetchInterval: 15000,
  })
  const clips = useQuery({
    queryKey: ['evidence', 'clips'],
    queryFn: async () => (await api.get<{ items: Clip[] }>('/evidence')).data.items,
    enabled: supervisor,
  })

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold">Evidence</h1>
        <p className="mt-1 max-w-3xl text-sm text-muted">
          A clip is saved only when a supervisor approves a request, and never by the person who asked. Saved clips are
          encrypted (AES-256), every view is logged, and they are deleted automatically after 30 days. Requests that
          are not decided while the video is still in memory expire and nothing is saved.
        </p>
      </div>
      <section className="space-y-2">
        <h2 className="font-semibold">Requests</h2>
        {(requests.data ?? []).map((r) => (
          <RequestRow key={r.id} req={r} canDecide={supervisor && r.requested_by.id !== user?.id} />
        ))}
        {requests.data?.length === 0 && <p className="text-sm text-muted">No requests yet.</p>}
      </section>
      {supervisor && (
        <section className="space-y-2">
          <h2 className="font-semibold">Saved clips</h2>
          {(clips.data ?? []).map((c) => (
            <ClipRow key={c.id} clip={c} />
          ))}
          {clips.data?.length === 0 && <p className="text-sm text-muted">No clips saved.</p>}
        </section>
      )}
    </div>
  )
}

function RequestRow({ req, canDecide }: { req: EvidenceRequest; canDecide: boolean }) {
  const queryClient = useQueryClient()
  const [note, setNote] = useState('')
  const [error, setError] = useState<string | null>(null)
  const decide = useMutation({
    mutationFn: (approve: boolean) =>
      api.post(`/evidence-requests/${req.id}/${approve ? 'approve' : 'reject'}`, { note: note || null }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['evidence'] })
      queryClient.invalidateQueries({ queryKey: ['alerts'] })
    },
    onError: (e) => setError(errorText(e)),
  })
  const tone = { pending: 'text-alert-amber', approved: 'text-ok', rejected: 'text-muted', expired: 'text-muted' }[req.status]
  return (
    <div className="rounded-lg border border-border bg-surface p-3 text-sm">
      <div className="flex flex-wrap justify-between gap-2">
        <div>
          <b>#{req.id}</b> · {req.alert ? `${ALERT_LABEL[req.alert.type]} at ${req.alert.location.area}` : `alert #${req.alert_id}`}
          <div className="text-xs text-muted">
            Asked by {req.requested_by.name} · {time(req.created_at)} · “{req.reason}”
          </div>
          {req.decided_by && (
            <div className="text-xs text-muted">
              {req.status} by {req.decided_by.name} · {time(req.decided_at)}
              {req.decision_note ? ` · ${req.decision_note}` : ''}
            </div>
          )}
        </div>
        <span className={`text-xs font-semibold uppercase ${tone}`}>{req.status}</span>
      </div>
      {req.status === 'pending' && canDecide && (
        <div className="mt-2 flex flex-wrap gap-2">
          <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} placeholder="Note (optional)"
            className="min-w-48 flex-1 rounded-md border border-border bg-surface-2 px-2.5 py-1 text-sm" />
          <button type="button" disabled={decide.isPending} onClick={() => decide.mutate(true)} className="rounded-md bg-ok px-3 py-1 text-xs font-semibold text-black">Approve & save</button>
          <button type="button" disabled={decide.isPending} onClick={() => decide.mutate(false)} className="rounded-md bg-surface-2 px-3 py-1 text-xs">Reject</button>
        </div>
      )}
      {req.status === 'pending' && !canDecide && <p className="mt-1 text-xs text-muted">Waiting for another supervisor.</p>}
      {error && <p className="mt-1 text-xs text-red-300">{error}</p>}
    </div>
  )
}

function ClipRow({ clip }: { clip: Clip }) {
  const [url, setUrl] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  async function view() {
    try {
      const r = await api.get<Blob>(`/evidence/${clip.id}`, { responseType: 'blob' })
      setUrl(URL.createObjectURL(r.data))
    } catch (e) {
      setError(errorText(e))
    }
  }
  return (
    <div className="rounded-lg border border-border bg-surface p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <b>Clip #{clip.id}</b> · alert #{clip.alert_id} · {clip.frames} frames · {(clip.size_bytes / 1024).toFixed(0)} KB
          <div className="text-xs text-muted">
            Saved {time(clip.created_at)} · {clip.deleted_at ? `deleted ${time(clip.deleted_at)}` : `deletes ${time(clip.expires_at)}`}
            {' · '}SHA-256 {clip.sha256.slice(0, 12)}…
          </div>
        </div>
        {!clip.deleted_at && !url && (
          <button type="button" onClick={view} className="rounded-md bg-surface-2 px-3 py-1 text-xs">View (logged)</button>
        )}
      </div>
      {url && <video src={url} controls className="mt-2 max-h-80 rounded-md" />}
      {error && <p className="mt-1 text-xs text-red-300">{error}</p>}
    </div>
  )
}
