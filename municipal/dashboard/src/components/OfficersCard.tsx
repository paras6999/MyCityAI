import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Users } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { listOfficers, setOfficerAvailable } from '../api/complaints'
import { useAuth } from '../auth/useAuth'
import { formatDay } from '../lib/format'

/**
 * Head of department: the department's officers, how much open work each has, and who is on leave.
 * Officers on leave are skipped by the 9 am auto-assignment (API.md §6.4, §6.7).
 */
export function OfficersCard() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const department = user?.department ?? null

  const officers = useQuery({
    queryKey: ['officers', department],
    queryFn: () => listOfficers(department!),
    enabled: !!department,
  })
  const toggle = useMutation({
    mutationFn: ({ id, available }: { id: number; available: boolean }) =>
      setOfficerAvailable(id, available),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['officers', department] }),
  })

  if (!department || !officers.data?.length) return null
  return (
    <section className="rounded-xl border border-border bg-surface p-4">
      <h2 className="flex items-center gap-1.5 text-sm font-semibold">
        <Users size={15} aria-hidden />
        {t('officers.title')}
      </h2>
      <p className="mt-0.5 text-xs text-muted">{t('officers.hint')}</p>
      <ul className="mt-3 grid gap-2 sm:grid-cols-2">
        {officers.data.map((officer) => (
          <li
            key={officer.id}
            className="flex items-center justify-between gap-2 rounded-lg border border-border px-3 py-2"
          >
            <div className="min-w-0">
              <div className="truncate text-sm font-medium">{officer.name}</div>
              <div className="text-xs text-muted">
                {t('actions.openCount', { count: officer.open_complaints ?? 0 })}
                {officer.on_leave_until && (
                  <span className="ml-1.5 rounded-full bg-info-bg px-1.5 py-0.5 text-[11px] text-info">
                    {t('leave.onLeaveUntil', { date: formatDay(officer.on_leave_until) })}
                  </span>
                )}
              </div>
            </div>
            {officer.on_leave_until ? (
              // approved leave request: the dates decide, not the tick box (API.md §6.18)
              <span className="shrink-0 text-xs font-medium text-info">{t('officers.onApprovedLeave')}</span>
            ) : (
              <label className="flex shrink-0 items-center gap-1.5 text-xs">
                <input
                  type="checkbox"
                  checked={officer.available !== false}
                  disabled={toggle.isPending}
                  onChange={(event) => toggle.mutate({ id: officer.id, available: event.target.checked })}
                />
                {officer.available === false ? t('actions.onLeave') : t('officers.available')}
              </label>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}
