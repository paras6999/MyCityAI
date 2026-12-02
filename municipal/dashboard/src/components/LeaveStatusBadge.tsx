import { useTranslation } from 'react-i18next'

import type { LeaveStatus } from '../api/types'

const TONE: Record<LeaveStatus, string> = {
  pending: 'bg-warning-bg text-warning',
  approved: 'bg-success-bg text-success',
  rejected: 'bg-danger-bg text-danger',
  cancelled: 'bg-neutral-bg text-muted',
}

export function LeaveStatusBadge({ status }: { status: LeaveStatus }) {
  const { t } = useTranslation()
  return (
    <span className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold ${TONE[status]}`}>
      {t(`leave.status.${status}`)}
    </span>
  )
}
