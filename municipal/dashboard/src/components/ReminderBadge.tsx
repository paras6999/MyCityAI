import { BellRing } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { formatDateTime } from '../lib/format'

/** "Reminded" while a head of department / chief officer reminder waits for the officer. */
export function ReminderBadge({ at }: { at?: string | null }) {
  const { t } = useTranslation()
  if (!at) return null
  return (
    <span
      className="inline-flex items-center gap-0.5 whitespace-nowrap rounded-full bg-warning-bg px-2 py-0.5 text-[11px] font-semibold text-warning"
      title={t('reminder.title', { time: formatDateTime(at) })}
    >
      <BellRing size={11} aria-hidden />
      {t('reminder.badge')}
    </span>
  )
}
