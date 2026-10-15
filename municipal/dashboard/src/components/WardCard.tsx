import { useMutation, useQueryClient } from '@tanstack/react-query'
import { MapPinned, TriangleAlert, UserCheck } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../api/client'
import { moveComplaintWard } from '../api/complaints'
import type { Complaint, Role } from '../api/types'
import { useWards } from '../hooks/useWards'
import { formatDateTime, wardLabel } from '../lib/format'
import { useToast } from './toast/toastContext'

const CAN_MOVE: Role[] = ['officer', 'ward_rep', 'mayor', 'admin']

/**
 * Ward of the complaint (official boundaries), a warning when it was reported right next to a
 * ward line, which ward rep handled it, and moving it to the correct ward (API.md §6.14).
 */
export function WardCard({ complaint, role }: { complaint: Complaint; role?: Role }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const toast = useToast()
  const { wards, byId } = useWards()
  const [open, setOpen] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const check = complaint.ward_check
  const canMove = !!role && CAN_MOVE.includes(role) && complaint.status !== 'merged'

  const move = useMutation({
    mutationFn: (body: { wardId: number; note: string }) =>
      moveComplaintWard(complaint.id, body.wardId, body.note),
    onSuccess: (updated) => {
      setError(null)
      setOpen(false)
      const ward = updated.location.ward_id ? byId.get(updated.location.ward_id) : undefined
      toast.show({ title: t('ward.moved_toast', { name: ward?.name ?? '' }), body: complaint.code })
      queryClient.invalidateQueries({ queryKey: ['complaint', complaint.id] })
      queryClient.invalidateQueries({ queryKey: ['timeline', complaint.id] })
      queryClient.invalidateQueries({ queryKey: ['complaints'] })
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : t('actions.failed')),
  })

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const wardId = Number(form.get('ward_id'))
    const note = String(form.get('ward_note')).trim()
    if (wardId && note.length >= 3) move.mutate({ wardId, note })
  }

  return (
    <div className="space-y-2 text-sm">
      {check?.near_border && (
        <p className="flex gap-2 rounded-lg bg-warning-bg px-3 py-2 text-warning">
          <TriangleAlert size={16} className="mt-0.5 shrink-0" aria-hidden />
          {t('ward.nearBorder', { distance: Math.round(check.border_distance_m) })}
        </p>
      )}
      {check?.moved && <p className="text-xs text-muted">{t('ward.moved')}</p>}

      <p className="flex items-center gap-1.5 text-muted">
        <UserCheck size={15} aria-hidden />
        {complaint.rep_handled_by
          ? t('ward.handledBy', {
              name: complaint.rep_handled_by.name ?? '—',
              time: complaint.rep_handled_at ? formatDateTime(complaint.rep_handled_at) : '',
            })
          : t('ward.notHandled')}
      </p>

      {canMove && !open && (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="flex items-center gap-1.5 text-xs font-semibold text-primary hover:underline"
        >
          <MapPinned size={14} aria-hidden />
          {t('ward.move')}
        </button>
      )}
      {canMove && open && (
        <form onSubmit={submit} className="space-y-2 rounded-lg border border-border p-3">
          {error && (
            <p role="alert" className="rounded-lg bg-danger-bg px-3 py-2 text-danger">
              {error}
            </p>
          )}
          <select
            name="ward_id"
            required
            defaultValue=""
            className="w-full rounded-lg border border-border bg-surface px-2.5 py-2"
          >
            <option value="" disabled>
              {t('ward.choose')}
            </option>
            {wards
              .filter((w) => w.id !== complaint.location.ward_id)
              .map((w) => (
                <option key={w.id} value={w.id}>
                  {wardLabel(w)}
                </option>
              ))}
          </select>
          <input
            name="ward_note"
            required
            minLength={3}
            maxLength={300}
            placeholder={t('ward.notePlaceholder')}
            className="w-full rounded-lg border border-border bg-surface px-2.5 py-2"
          />
          <div className="flex gap-2">
            <button
              type="submit"
              disabled={move.isPending}
              className="rounded-lg bg-primary px-3 py-1.5 font-semibold text-white hover:bg-primary-dark disabled:opacity-50"
            >
              {t('ward.moveButton')}
            </button>
            <button type="button" onClick={() => setOpen(false)} className="rounded-lg px-3 py-1.5 text-muted">
              {t('common.cancel')}
            </button>
          </div>
        </form>
      )}
    </div>
  )
}
