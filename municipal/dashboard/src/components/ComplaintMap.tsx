import 'leaflet/dist/leaflet.css'

import { CircleMarker, MapContainer, Polygon, TileLayer } from 'react-leaflet'

import { useWardBoundaries } from '../hooks/useWards'

/** Small OpenStreetMap view with a marker at the complaint location and its ward outline. */
export function ComplaintMap({ lat, lng, wardNumber }: { lat: number; lng: number; wardNumber?: number }) {
  const { byNumber } = useWardBoundaries()
  const ring = wardNumber ? byNumber.get(wardNumber) : undefined
  return (
    <MapContainer
      center={[lat, lng]}
      zoom={16}
      scrollWheelZoom={false}
      className="h-56 w-full rounded-lg"
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      {ring && (
        <Polygon
          positions={ring}
          pathOptions={{ color: '#7c3aed', weight: 2, dashArray: '6 4', fillOpacity: 0.04 }}
        />
      )}
      {/* CircleMarker avoids Leaflet's default icon images, which break in bundlers. */}
      <CircleMarker
        center={[lat, lng]}
        radius={10}
        pathOptions={{ color: '#1d4ed8', fillColor: '#1d4ed8', fillOpacity: 0.35, weight: 2 }}
      />
    </MapContainer>
  )
}
