import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Merge, Route } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { ApiError } from '../api/client'
import { listRoadSuggestions, mergeComplaints, type RoadGroup } from '../api/roads'
import { useAuth } from '../auth/useAuth'
import { formatDateTime } from '../lib/format'
import { useToast } from './toast/toastContext'

const BASE: Record<string, string> = { officer: '/officer', dept_head: '/head', admin: '/admin' }

/**
 * Same-road suggestions (API.md §6.16): open complaints of the same problem on one road.
 * Nothing is merged automatically — the officer picks the main complaint and decides.
 */
export function RoadSuggestions() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const canAct = !!user && user.role in BASE
  const { data } = useQuery({
    queryKey: ['roadSuggestions'],
    queryFn: listRoadSuggestions,
    enabled: canAct,
  })
  if (!canAct || !data?.length) return null
  return (
    <section className="rounded-xl border border-info/30 bg-info-bg/60 p-4">
      <h2 className="flex items-center gap-2 text-sm font-semibold text-info">
        <Route size={16} aria-hidden />
        {t('roads.title', { count: data.length })}
      </h2>
      <p className="mt-0.5 text-xs text-muted">{t('roads.hint')}</p>
      <ul className="mt-3 space-y-2">
        {data.map((group) => (
          <RoadGroupItem key={group.complaints.map((c) => c.id).join('-')} group={group} base={BASE[user.role]} />
        ))}
      </ul>
    </section>
  )
}

function RoadGroupItem({ group, base }: { group: RoadGroup; base: string }) {
  const { t } = useTranslation()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const [main, setMain] = useState(group.complaints[0].id)
  const [chosen, setChosen] = useState<Set<number>>(new Set(group.complaints.map((c) => c.id)))

  const merge = useMutation({
    mutationFn: (note: string) =>
      mergeComplaints(
        main,
        [...chosen].filter((id) => id !== main),
        note,
      ),
    onSuccess: (complaint) => {
      queryClient.invalidateQueries({ queryKey: ['roadSuggestions'] })
      queryClient.invalidateQueries({ queryKey: ['complaints'] })
      toast.show({ title: t('roads.merged', { code: complaint.code }), href: `${base}/complaints/${complaint.id}` })
    },
    onError: (error) =>
      toast.show({ title: t('roads.failed'), body: error instanceof ApiError ? error.message : undefined }),
  })

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const note = String(new FormData(event.currentTarget).get('note') ?? '').trim()
    if (note.length >= 3) merge.mutate(note)
  }

  const road = group.road_name ?? (group.road_key ? t('roads.unnamed') : t('roads.nearby'))
  const others = [...chosen].filter((id) => id !== main).length

  return (
    <li className="rounded-lg bg-surface p-3 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="font-semibold">
            {t(`category.${group.category}`)} · {road}
          </div>
          <div className="text-xs text-muted">
            {t('roads.summary', { count: group.complaints.length, span: group.span_m })}
          </div>
        </div>
        <button
          type="button"
          onClick={() => setOpen(!open)}
          className="rounded-md border border-border px-2.5 py-1 text-xs font-semibold hover:bg-neutral-bg"
        >
          {open ? t('roads.close') : t('roads.review')}
        </button>
      </div>
      {open && (
        <form onSubmit={onSubmit} className="mt-3 space-y-2">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="text-muted">
                <th className="py-1 pr-2">{t('roads.main')}</th>
                <th className="py-1 pr-2">{t('roads.include')}</th>
                <th className="py-1 pr-2">{t('roads.complaint')}</th>
                <th className="py-1 pr-2">{t('queue.col.priority')}</th>
                <th className="py-1">{t('queue.col.reported')}</th>
              </tr>
            </thead>
            <tbody>
              {group.complaints.map((c) => (
                <tr key={c.id} className="border-t border-neutral-bg">
                  <td className="py-1.5 pr-2">
                    <input
                      type="radio"
                      name="main"
                      checked={main === c.id}
                      onChange={() => {
                        setMain(c.id)
                        setChosen(new Set([...chosen, c.id]))
                      }}
                      aria-label={t('roads.main')}
                    />
                  </td>
                  <td className="py-1.5 pr-2">
                    <input
                      type="checkbox"
                      checked={chosen.has(c.id)}
                      disabled={main === c.id}
                      onChange={(e) => {
                        const next = new Set(chosen)
                        if (e.target.checked) next.add(c.id)
                        else next.delete(c.id)
                        setChosen(next)
                      }}
                      aria-label={t('roads.include')}
                    />
                  </td>
                  <td className="py-1.5 pr-2">
                    <Link to={`${base}/complaints/${c.id}`} className="font-medium text-primary hover:underline">
                      {c.code}
                    </Link>
                    <div className="max-w-xs truncate text-muted">{c.description}</div>
                  </td>
                  <td className="py-1.5 pr-2">{c.priority_score}</td>
                  <td className="whitespace-nowrap py-1.5">{formatDateTime(c.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <input
            name="note"
            required
            minLength={3}
            placeholder={t('roads.notePlaceholder')}
            className="w-full rounded-md border border-border px-2.5 py-1.5 text-sm"
          />
          <button
            type="submit"
            disabled={merge.isPending || others === 0}
            className="flex items-center gap-1.5 rounded-md bg-primary px-3 py-1.5 text-xs font-semibold text-white hover:bg-primary-dark disabled:opacity-60"
          >
            <Merge size={14} aria-hidden />
            {t('roads.merge', { count: others })}
          </button>
        </form>
      )}
    </li>
  )
}
