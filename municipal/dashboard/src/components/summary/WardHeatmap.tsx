import 'leaflet/dist/leaflet.css'

import { useTranslation } from 'react-i18next'
import { MapContainer, Polygon, TileLayer, Tooltip } from 'react-leaflet'

import type { WardSummary } from '../../api/types'
import { useCity } from '../../hooks/useCity'
import { useWardBoundaries } from '../../hooks/useWards'
import { formatPercent, rateTone, TONE_HEX, type Tone } from '../../lib/format'

/**
 * Ward boundaries of this city's prabhags, each filled by its resolution rate; more
 * pending complaints = stronger fill, overdue complaints = thick outline.
 */
export function WardHeatmap({
  wards,
  height = 'h-80',
  onSelect,
}: {
  wards: WardSummary[]
  height?: string
  onSelect?: (ward: WardSummary) => void
}) {
  const { t } = useTranslation()
  const { byNumber } = useWardBoundaries()
  const { center, zoom } = useCity()
  const maxPending = Math.max(1, ...wards.map((w) => w.pending))
  const legend: Tone[] = ['success', 'warning', 'danger', 'neutral']

  return (
    <div>
      <MapContainer center={center} zoom={zoom} scrollWheelZoom={false} className={`${height} w-full rounded-lg`}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {wards.map((w) => {
          const ring = byNumber.get(w.number)
          if (!ring) return null
          const colour = TONE_HEX[rateTone(w.resolution_rate, w.total)]
          return (
            <Polygon
              key={w.ward_id}
              positions={ring}
              pathOptions={{
                color: colour,
                fillColor: colour,
                fillOpacity: 0.15 + 0.45 * Math.sqrt(w.pending / maxPending),
                weight: w.overdue ? 3 : 1.5,
              }}
              eventHandlers={onSelect ? { click: () => onSelect(w) } : undefined}
            >
              <Tooltip sticky>
                <strong>{t('overview.wardLabel', { number: w.number, name: w.name })}</strong>
                <br />
                {t('overview.tooltip', {
                  pending: w.pending,
                  overdue: w.overdue,
                  rate: w.total ? formatPercent(w.resolution_rate) : '—',
                })}
              </Tooltip>
            </Polygon>
          )
        })}
      </MapContainer>
      <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
        {legend.map((tone) => (
          <span key={tone} className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full" style={{ background: TONE_HEX[tone] }} aria-hidden />
            {t(`overview.legend.${tone}`)}
          </span>
        ))}
        <span>{t('overview.legend.size')}</span>
      </div>
    </div>
  )
}
