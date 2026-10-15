import { useQuery } from '@tanstack/react-query'

import { getWardBoundaries, getWards } from '../api/wards'

/** All wards plus a lookup by id. Cached for the whole session. */
export function useWards() {
  const query = useQuery({ queryKey: ['wards'], queryFn: getWards, staleTime: Infinity })
  const byId = new Map((query.data ?? []).map((ward) => [ward.id, ward]))
  return { ...query, wards: query.data ?? [], byId }
}

/** Official ward polygons, by ward number. Cached for the whole session. */
export function useWardBoundaries() {
  const query = useQuery({ queryKey: ['wardBoundaries'], queryFn: getWardBoundaries, staleTime: Infinity })
  const byNumber = new Map(
    (query.data?.features ?? []).map((f) => [
      f.properties.number,
      // GeoJSON is [lng, lat]; Leaflet wants [lat, lng]
      f.geometry.coordinates[0].map(([lng, lat]) => [lat, lng] as [number, number]),
    ]),
  )
  return { ...query, byNumber }
}
