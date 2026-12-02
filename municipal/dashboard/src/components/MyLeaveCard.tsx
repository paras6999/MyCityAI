import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarOff } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../api/client'
import { cancelLeave, listLeave, requestLeave } from '../api/leave'
import { formatDayRange, todayIst } from '../lib/format'
import { LeaveStatusBadge } from './LeaveStatusBadge'
import { useToast } from './toast/toastContext'

const input = 'rounded-lg border border-border bg-surface px-2.5 py-2 text-sm'

/**
 * Officer: ask the head of department for leave and follow the answer. While approved leave
 * covers a day, the 9 am auto-assignment gives the officer no complaints (API.md §6.18).
 */
export function MyLeaveCard() {
  const { t } = useTranslation()
  const toast = useToast()
  const queryClient = useQueryClient()
  const today = todayIst()
  const [open, setOpen] = useState(false)
  const [start, setStart] = useState(today)
  const [end, setEnd] = useState(today)
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)

  const mine = useQuery({ queryKey: ['leave', 'mine'], queryFn: () => listLeave() })
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['leave'] })
  const onError = (err: unknown) => setError(err instanceof ApiError ? err.message : t('actions.failed'))

  const ask = useMutation({
    mutationFn: requestLeave,
    onSuccess: (leave) => {
      toast.show({ title: t('leave.sent'), body: formatDayRange(leave.start_date, leave.end_date) })
      setOpen(false)
      setReason('')
      setError(null)
      refresh()
    },
    onError,
  })
  const cancel = useMutation({ mutationFn: cancelLeave, onSuccess: refresh, onError })

  function submit(event: FormEvent) {
    event.preventDefault()
    setError(null)
    ask.mutate({ start_date: start, end_date: end < start ? start : end, reason: reason.trim() })
  }

  // current and upcoming first; finished ones only while recent
  const items = (mine.data ?? []).filter((leave) => leave.end_date >= today || leave.status === 'pending').slice(0, 5)

  return (
    <section className="rounded-xl border border-border bg-surface p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-1.5 text-sm font-semibold">
            <CalendarOff size={15} aria-hidden />
            {t('leave.myTitle')}
          </h2>
          <p className="mt-0.5 text-xs text-muted">{t('leave.myHint')}</p>
        </div>
        {!open && (
          <button
            type="button"
            onClick={() => setOpen(true)}
            className="shrink-0 rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-white"
          >
            {t('leave.request')}
          </button>
        )}
      </div>

      {open && (
        <form onSubmit={submit} className="mt-3 grid gap-2 sm:grid-cols-[auto_auto_1fr_auto] sm:items-end">
          <label className="grid gap-1 text-xs text-muted">
            {t('leave.from')}
            <input
              type="date"
              required
              min={today}
              value={start}
              onChange={(event) => setStart(event.target.value)}
              className={input}
            />
          </label>
          <label className="grid gap-1 text-xs text-muted">
            {t('leave.to')}
            <input
              type="date"
              required
              min={start}
              value={end}
              onChange={(event) => setEnd(event.target.value)}
              className={input}
            />
          </label>
          <label className="grid gap-1 text-xs text-muted">
            {t('leave.reason')}
            <input
              required
              minLength={3}
              maxLength={500}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder={t('leave.reasonPlaceholder')}
              className={input}
            />
          </label>
          <div className="flex gap-2">
            <button
              type="submit"
              disabled={ask.isPending}
              className="rounded-lg bg-primary px-3 py-2 text-sm font-semibold text-white disabled:opacity-60"
            >
              {t('leave.send')}
            </button>
            <button
              type="button"
              onClick={() => {
                setOpen(false)
                setError(null)
              }}
              className="rounded-lg border border-border px-3 py-2 text-sm"
            >
              {t('common.cancel')}
            </button>
          </div>
        </form>
      )}
      {error && <p className="mt-2 text-xs text-danger">{error}</p>}

      {items.length > 0 && (
        <ul className="mt-3 divide-y divide-neutral-bg">
          {items.map((leave) => (
            <li key={leave.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm">
              <span className="font-medium">{formatDayRange(leave.start_date, leave.end_date)}</span>
              <span className="text-xs text-muted">{t('leave.days', { count: leave.days })}</span>
              <LeaveStatusBadge status={leave.status} />
              <span className="min-w-0 flex-1 truncate text-xs text-muted">
                {leave.decision_note ? `${leave.decided_by?.name ?? ''}: ${leave.decision_note}` : leave.reason}
              </span>
              {(leave.status === 'pending' || leave.status === 'approved') && (
                <button
                  type="button"
                  disabled={cancel.isPending}
                  onClick={() => cancel.mutate(leave.id)}
                  className="text-xs font-semibold text-danger hover:underline"
                >
                  {leave.status === 'pending' ? t('leave.withdraw') : t('leave.cancelLeave')}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
