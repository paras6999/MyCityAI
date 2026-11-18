import 'leaflet/dist/leaflet.css'

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ClipboardPlus, ShieldCheck } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { CircleMarker, MapContainer, TileLayer, Tooltip } from 'react-leaflet'
import { Link, useNavigate } from 'react-router-dom'

import { ApiError } from '../api/client'
import {
  createInsightWorkOrder,
  getCongestion,
  getHotspots,
  getRecommendations,
  type Hotspot,
} from '../api/insights'
import { useAuth } from '../auth/useAuth'
import { ExportButtons } from '../components/ExportButtons'
import { Section } from '../components/summary/Section'
import { useToast } from '../components/toast/toastContext'
import { useCity } from '../hooks/useCity'
import { useWards } from '../hooks/useWards'
import { TONE_HEX, wardLabel } from '../lib/format'

// accidents in the period → colour (same thresholds as the backend's recommendations)
const tone = (h: Hotspot) => (h.accidents >= 10 ? 'danger' : h.accidents >= 5 ? 'warning' : 'neutral')

function Empty({ text }: { text: string }) {
  return <p className="py-6 text-center text-sm text-muted">{text}</p>
}

/**
 * Infra Insights (API.md §9): where accidents and traffic jams happen, and what to improve.
 * Built only from anonymous monthly counts sent by the police system — no video, no people.
 */
export function InsightsPage({ base }: { base: string }) {
  const { t } = useTranslation()
  const { user } = useAuth()
  const navigate = useNavigate()
  const toast = useToast()
  const queryClient = useQueryClient()
  const { byId: wards } = useWards()
  const { center, zoom } = useCity()
  const canAct = user?.role === 'admin' // work orders: the commissioner / chief officer

  const hotspots = useQuery({ queryKey: ['insights', 'hotspots'], queryFn: getHotspots })
  const roads = useQuery({ queryKey: ['insights', 'congestion'], queryFn: getCongestion })
  const recs = useQuery({ queryKey: ['insights', 'recommendations'], queryFn: getRecommendations })

  const workOrder = useMutation({
    mutationFn: createInsightWorkOrder,
    onSuccess: (complaint) => {
      queryClient.invalidateQueries({ queryKey: ['insights'] })
      queryClient.invalidateQueries({ queryKey: ['complaints'] })
      toast.show({ title: t('suggestions.workOrderCreated'), body: complaint.code })
      navigate(`${base}/complaints/${complaint.id}`)
    },
    onError: (error) =>
      toast.show({ title: t('insights.failed'), body: error instanceof ApiError ? error.message : undefined }),
  })

  const spots = hotspots.data ?? []
  const most = Math.max(1, ...spots.map((h) => h.accidents))
  const months = Math.max(0, ...spots.map((h) => h.months))

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">{t('nav.infraInsights')}</h1>
          <p className="mt-1 text-sm text-muted">{t('insights.subtitle')}</p>
        </div>
        <ExportButtons excel={false} />
      </div>

      <p className="flex items-center gap-2 rounded-lg bg-success-bg px-4 py-2.5 text-sm text-success">
        <ShieldCheck size={16} aria-hidden className="shrink-0" />
        {t('insights.privacy')}
      </p>

      {hotspots.isError && (
        <p className="rounded-lg bg-danger-bg px-4 py-3 text-sm text-danger">{t('overview.loadError')}</p>
      )}

      <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
        <Section
          title={t('insights.hotspots')}
          subtitle={months ? t('insights.hotspotsHint', { count: months }) : undefined}
        >
          {!hotspots.data ? (
            <Empty text={t('common.loading')} />
          ) : spots.length === 0 ? (
            <Empty text={t('insights.noData')} />
          ) : (
            <>
              <MapContainer center={center} zoom={zoom + 1} scrollWheelZoom={false} className="h-96 w-full rounded-lg">
                <TileLayer
                  attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />
                {spots.map((h) => (
                  <CircleMarker
                    key={h.location_id}
                    center={[h.lat, h.lng]}
                    radius={8 + 16 * Math.sqrt(h.accidents / most)}
                    pathOptions={{ color: TONE_HEX[tone(h)], fillColor: TONE_HEX[tone(h)], fillOpacity: 0.45, weight: 2 }}
                  >
                    <Tooltip>
                      <strong>{h.name}</strong>
                      <br />
                      {t('insights.accidents', { count: h.accidents })}
                      {h.peak_hours && ` · ${t('insights.peak', { hours: h.peak_hours })}`}
                    </Tooltip>
                  </CircleMarker>
                ))}
              </MapContainer>
              <table className="mt-3 w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-border text-xs font-semibold text-muted">
                    <th className="py-2 pr-3">{t('insights.col.place')}</th>
                    <th className="py-2 pr-3">{t('queue.col.ward')}</th>
                    <th className="py-2 pr-3">{t('insights.col.accidents')}</th>
                    <th className="py-2">{t('insights.col.peak')}</th>
                  </tr>
                </thead>
                <tbody>
                  {spots.map((h) => {
                    const ward = h.ward_id ? wards.get(h.ward_id) : undefined
                    return (
                      <tr key={h.location_id} className="border-b border-neutral-bg last:border-0">
                        <td className="py-2 pr-3 font-medium">{h.name}</td>
                        <td className="py-2 pr-3 text-muted">{ward ? wardLabel(ward) : '—'}</td>
                        <td className="py-2 pr-3 font-semibold" style={{ color: TONE_HEX[tone(h)] }}>
                          {h.accidents}
                        </td>
                        <td className="py-2 text-muted">{h.peak_hours ? `${h.peak_hours} h` : '—'}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </>
          )}
        </Section>

        <div className="space-y-4">
          <Section title={t('insights.recommendations')} subtitle={t('insights.recommendationsHint')}>
            {!recs.data ? (
              <Empty text={t('common.loading')} />
            ) : recs.data.length === 0 ? (
              <Empty text={t('insights.noRecommendations')} />
            ) : (
              <ul className="space-y-3">
                {recs.data.map((rec) => (
                  <li key={rec.id} className="rounded-lg border border-border p-3">
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-sm font-semibold">{rec.title}</p>
                      {rec.status === 'actioned' && (
                        <span className="shrink-0 rounded-full bg-success-bg px-2 py-0.5 text-xs font-semibold text-success">
                          {t('insights.actioned')}
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 text-xs text-muted">{rec.reason}</p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {rec.actions.map((action) => (
                        <span key={action} className="rounded-full bg-primary-light px-2 py-0.5 text-xs text-primary">
                          {t(`insights.action.${action}`, { defaultValue: action })}
                        </span>
                      ))}
                    </div>
                    {rec.status === 'open' && canAct && (
                      <button
                        type="button"
                        disabled={workOrder.isPending}
                        onClick={() => workOrder.mutate(rec.id)}
                        className="mt-3 flex items-center gap-1.5 rounded-md bg-primary px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-primary-dark disabled:opacity-60 print:hidden"
                      >
                        <ClipboardPlus size={14} aria-hidden />
                        {t('suggestions.workOrder')}
                      </button>
                    )}
                    {rec.status === 'actioned' && rec.complaint_id && (
                      <Link
                        to={`${base}/complaints/${rec.complaint_id}`}
                        className="mt-2 inline-block text-xs font-semibold text-primary hover:underline print:hidden"
                      >
                        {t('insights.viewWorkOrder')}
                      </Link>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </Section>

          <Section title={t('insights.congestion')} subtitle={t('insights.congestionHint')}>
            {!roads.data ? (
              <Empty text={t('common.loading')} />
            ) : roads.data.length === 0 ? (
              <Empty text={t('insights.noData')} />
            ) : (
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-border text-xs font-semibold text-muted">
                    <th className="py-2 pr-3">{t('insights.col.road')}</th>
                    <th className="py-2 pr-3">{t('insights.col.busy')}</th>
                    <th className="py-2">{t('insights.col.speed')}</th>
                  </tr>
                </thead>
                <tbody>
                  {roads.data.map((road) => (
                    <tr key={road.road} className="border-b border-neutral-bg last:border-0">
                      <td className="py-2 pr-3 font-medium">{road.road}</td>
                      <td className="py-2 pr-3 text-muted">{road.peak_windows.map((w) => `${w} h`).join(', ')}</td>
                      <td className={`py-2 font-semibold ${road.avg_speed_kmph < 12 ? 'text-danger' : ''}`}>
                        {road.avg_speed_kmph} km/h
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Section>
        </div>
      </div>
    </div>
  )
}
