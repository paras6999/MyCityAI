import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarOff } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../api/client'
import { decideLeave, listLeave } from '../api/leave'
import type { LeaveRequest } from '../api/types'
import { formatDayRange, todayIst } from '../lib/format'
import { LeaveStatusBadge } from './LeaveStatusBadge'

/**
 * Head of department (admin: every department): leave requests waiting for a decision, and
 * approved leave that is on now or coming up. Approved days get no automatic complaints
 * (API.md §6.18).
 */
export function LeaveRequestsCard() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const today = todayIst()

  const all = useQuery({ queryKey: ['leave', 'department'], queryFn: () => listLeave() })
  const pending = (all.data ?? []).filter((leave) => leave.status === 'pending')
  const upcoming = (all.data ?? [])
    .filter((leave) => leave.status === 'approved' && leave.end_date >= today)
    .sort((a, b) => a.start_date.localeCompare(b.start_date))

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['leave'] })
    queryClient.invalidateQueries({ queryKey: ['officers'] })
  }

  if (!pending.length && !upcoming.length) return null
  return (
    <section className="rounded-xl border border-border bg-surface p-4">
      <h2 className="flex items-center gap-1.5 text-sm font-semibold">
        <CalendarOff size={15} aria-hidden />
        {t('leave.requestsTitle')}
        {pending.length > 0 && (
          <span className="rounded-full bg-warning-bg px-2 py-0.5 text-[11px] text-warning">{pending.length}</span>
        )}
      </h2>
      <p className="mt-0.5 text-xs text-muted">{t('leave.requestsHint')}</p>
      {pending.length > 0 && (
        <ul className="mt-3 grid gap-2">
          {pending.map((leave) => (
            <PendingRow key={leave.id} leave={leave} onDone={refresh} />
          ))}
        </ul>
      )}
      {upcoming.length > 0 && (
        <>
          <h3 className="mt-4 text-xs font-semibold uppercase tracking-wide text-muted">{t('leave.upcoming')}</h3>
          <ul className="mt-1 divide-y divide-neutral-bg">
            {upcoming.map((leave) => (
              <li key={leave.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-1.5 text-sm">
                <span className="font-medium">{leave.officer.name}</span>
                <span>{formatDayRange(leave.start_date, leave.end_date)}</span>
                <LeaveStatusBadge status={leave.status} />
                {leave.start_date <= today && <span className="text-xs text-info">{t('leave.onLeaveToday')}</span>}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}

function PendingRow({ leave, onDone }: { leave: LeaveRequest; onDone: () => void }) {
  const { t } = useTranslation()
  const [rejecting, setRejecting] = useState(false)
  const [note, setNote] = useState('')
  const [error, setError] = useState<string | null>(null)
  const decide = useMutation({
    mutationFn: ({ decision, note }: { decision: 'approve' | 'reject'; note?: string }) =>
      decideLeave(leave.id, decision, note),
    onSuccess: onDone,
    onError: (err) => setError(err instanceof ApiError ? err.message : t('actions.failed')),
  })

  return (
    <li className="rounded-lg border border-border px-3 py-2">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
        <span className="font-semibold">{leave.officer.name}</span>
        <span>{formatDayRange(leave.start_date, leave.end_date)}</span>
        <span className="text-xs text-muted">{t('leave.days', { count: leave.days })}</span>
      </div>
      <p className="mt-0.5 text-xs text-muted">{leave.reason}</p>
      {rejecting ? (
        <form
          className="mt-2 flex flex-wrap gap-2"
          onSubmit={(event) => {
            event.preventDefault()
            decide.mutate({ decision: 'reject', note: note.trim() })
          }}
        >
          <input
            required
            autoFocus
            maxLength={500}
            value={note}
            onChange={(event) => setNote(event.target.value)}
            placeholder={t('leave.rejectReason')}
            className="min-w-0 flex-1 rounded-lg border border-border bg-surface px-2.5 py-1.5 text-sm"
          />
          <button
            type="submit"
            disabled={decide.isPending}
            className="rounded-lg bg-danger px-3 py-1.5 text-xs font-semibold text-white"
          >
            {t('leave.reject')}
          </button>
          <button
            type="button"
            onClick={() => setRejecting(false)}
            className="rounded-lg border border-border px-3 py-1.5 text-xs"
          >
            {t('common.cancel')}
          </button>
        </form>
      ) : (
        <div className="mt-2 flex gap-2">
          <button
            type="button"
            disabled={decide.isPending}
            onClick={() => decide.mutate({ decision: 'approve' })}
            className="rounded-lg bg-success px-3 py-1.5 text-xs font-semibold text-white"
          >
            {t('leave.approve')}
          </button>
          <button
            type="button"
            disabled={decide.isPending}
            onClick={() => setRejecting(true)}
            className="rounded-lg border border-danger px-3 py-1.5 text-xs font-semibold text-danger"
          >
            {t('leave.reject')}
          </button>
        </div>
      )}
      {error && <p className="mt-1 text-xs text-danger">{error}</p>}
    </li>
  )
}
