import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Ban } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../api/client'
import { blockCitizen, unblockCitizen } from '../api/complaints'
import type { Complaint, ReporterTrust, Role } from '../api/types'

const TONE: Record<ReporterTrust['level'], string> = {
  good: 'bg-success-bg text-success',
  watch: 'bg-warning-bg text-warning',
  low: 'bg-danger-bg text-danger',
}
const CAN_BLOCK: Role[] = ['dept_head', 'admin']

/**
 * The reporter's trust score (only confirmed false complaints lower it) and, for the head of
 * department / chief officer, blocking a citizen who keeps filing false complaints (§6.13).
 */
export function ReporterTrustCard({ complaint, role }: { complaint: Complaint; role?: Role }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [error, setError] = useState<string | null>(null)
  const trust = complaint.reporter_trust
  const reporter = complaint.reporter
  const blocked = !!reporter?.blocked
  const canBlock = !!role && CAN_BLOCK.includes(role)

  const toggle = useMutation({
    mutationFn: (reason: string | null) =>
      reason ? blockCitizen(reporter!.id, reason) : unblockCitizen(reporter!.id),
    onSuccess: () => {
      setError(null)
      queryClient.invalidateQueries({ queryKey: ['complaint', complaint.id] })
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : t('actions.failed')),
  })

  function onClick() {
    if (blocked) {
      toggle.mutate(null)
      return
    }
    const reason = window.prompt(t('trust.blockPrompt'))?.trim()
    if (reason && reason.length >= 3) toggle.mutate(reason)
  }

  if (!reporter) return null
  return (
    <div className="mt-1 flex flex-wrap items-center gap-1.5">
      {trust && (
        <span
          className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${TONE[trust.level]}`}
          title={t('trust.title', { resolved: trust.resolved, falseCount: trust.confirmed_false })}
        >
          {t('trust.badge', { score: trust.score })}
        </span>
      )}
      {blocked && (
        <span className="rounded-full bg-danger-bg px-2 py-0.5 text-[11px] font-semibold text-danger">
          {t('trust.blocked')}
        </span>
      )}
      {canBlock && (
        <button
          type="button"
          onClick={onClick}
          disabled={toggle.isPending}
          className="flex items-center gap-1 text-[11px] font-semibold text-danger hover:underline disabled:opacity-50"
        >
          <Ban size={12} aria-hidden />
          {t(blocked ? 'trust.unblock' : 'trust.block')}
        </button>
      )}
      {error && <span className="w-full text-[11px] text-danger">{error}</span>}
    </div>
  )
}
