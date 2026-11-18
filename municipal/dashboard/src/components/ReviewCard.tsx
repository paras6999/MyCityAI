import { useMutation, useQueryClient } from '@tanstack/react-query'
import { RotateCcw, ShieldCheck } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../api/client'
import { decideReview } from '../api/complaints'
import type { Complaint, Role } from '../api/types'
import { formatDateTime } from '../lib/format'
import { useToast } from './toast/toastContext'

const DECIDERS: Role[] = ['dept_head', 'admin']

/**
 * Who rejected the complaint and, when a citizen appealed / a random check / a new report
 * questions the rejection, the head of department's or chief officer's decision (API.md §6.13).
 */
export function ReviewCard({ complaint, role }: { complaint: Complaint; role?: Role }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const toast = useToast()
  const [error, setError] = useState<string | null>(null)
  const review = complaint.review
  // a second appeal (RTS) is decided by the chief officer / commissioner only
  const canDecide =
    !!complaint.review_pending &&
    !!role &&
    DECIDERS.includes(role) &&
    !(complaint.review?.level === 2 && role !== 'admin')

  const decide = useMutation({
    mutationFn: (body: { decision: 'upheld' | 'overturned'; note: string }) =>
      decideReview(complaint.id, body.decision, body.note),
    onSuccess: (_, body) => {
      setError(null)
      toast.show({ title: t(`review.done.${body.decision}`), body: complaint.code })
      queryClient.invalidateQueries({ queryKey: ['complaint', complaint.id] })
      queryClient.invalidateQueries({ queryKey: ['timeline', complaint.id] })
      queryClient.invalidateQueries({ queryKey: ['complaints'] })
      queryClient.invalidateQueries({ queryKey: ['summary'] })
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : t('actions.failed')),
  })

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const submitter = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null
    const decision = submitter?.value as 'upheld' | 'overturned' | undefined
    const note = String(new FormData(event.currentTarget).get('review_note')).trim()
    if (decision && note.length >= 3) decide.mutate({ decision, note })
  }

  return (
    <div className="space-y-3 text-sm">
      {complaint.rejected_by && (
        <p className="text-muted">
          {t('review.rejectedBy', { name: complaint.rejected_by.name ?? '—' })}
        </p>
      )}

      {review && (
        <div
          className={`rounded-lg px-3 py-2.5 ${complaint.review_pending ? 'bg-warning-bg' : 'bg-neutral-bg'}`}
        >
          <div className="font-semibold">
            {t(`review.reason.${review.reason}`, { code: review.related_code ?? '' })}
            {review.level === 2 && (
              <span className="ml-2 rounded-full bg-danger-bg px-2 py-0.5 text-xs font-semibold text-danger">
                {t('review.secondAppeal')}
              </span>
            )}
          </div>
          {review.appeal_reason && <p className="mt-1">“{review.appeal_reason}”</p>}
          <div className="mt-1 text-xs text-muted">{formatDateTime(review.requested_at)}</div>
          {review.decision && (
            <p className="mt-2">
              <span className={`font-semibold ${review.decision === 'overturned' ? 'text-success' : 'text-neutral'}`}>
                {t(`review.decision.${review.decision}`)}
              </span>
              {review.note ? ` — ${review.note}` : ''}
            </p>
          )}
        </div>
      )}

      {canDecide && (
        <form onSubmit={submit} className="space-y-2">
          <p className="text-xs text-muted">{t('review.help')}</p>
          {error && (
            <p role="alert" className="rounded-lg bg-danger-bg px-3 py-2 text-danger">
              {error}
            </p>
          )}
          <textarea
            name="review_note"
            required
            minLength={3}
            maxLength={500}
            rows={2}
            placeholder={t('review.notePlaceholder')}
            className="w-full rounded-lg border border-border bg-surface px-2.5 py-2"
          />
          <div className="flex flex-wrap gap-2">
            <button
              type="submit"
              value="overturned"
              disabled={decide.isPending}
              className="flex items-center gap-1.5 rounded-lg bg-primary px-3 py-2 font-semibold text-white hover:bg-primary-dark disabled:opacity-50"
            >
              <RotateCcw size={15} aria-hidden />
              {t('review.overturn')}
            </button>
            <button
              type="submit"
              value="upheld"
              disabled={decide.isPending}
              className="flex items-center gap-1.5 rounded-lg border border-border px-3 py-2 font-semibold hover:bg-neutral-bg disabled:opacity-50"
            >
              <ShieldCheck size={15} aria-hidden />
              {t('review.uphold')}
            </button>
          </div>
        </form>
      )}
    </div>
  )
}
