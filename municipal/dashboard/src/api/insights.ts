import { api } from './client'
import type { Complaint, ListResponse } from './types'

// Infrastructure insights (API.md §9): anonymous accident and congestion statistics that the
// police system sends over the bridge. Everyone: city, ward rep: own ward; work orders: admin.

export interface Hotspot {
  location_id: string
  name: string
  lat: number
  lng: number
  ward_id: number | null
  accidents: number
  /** Months with data that the count covers */
  months: number
  /** "19-21" */
  peak_hours: string | null
}

export interface CongestedRoad {
  road: string
  peak_windows: string[]
  avg_speed_kmph: number
}

export interface Recommendation {
  id: number
  location_id: string
  title: string
  reason: string
  actions: string[]
  status: 'open' | 'actioned'
  ward_id?: number | null
  complaint_id?: number | null
}

export async function getHotspots(): Promise<Hotspot[]> {
  const { data } = await api.get<ListResponse<Hotspot>>('/insights/hotspots')
  return data.items
}

export async function getCongestion(): Promise<CongestedRoad[]> {
  const { data } = await api.get<ListResponse<CongestedRoad>>('/insights/congestion')
  return data.items
}

export async function getRecommendations(): Promise<Recommendation[]> {
  const { data } = await api.get<ListResponse<Recommendation>>('/insights/recommendations')
  return data.items
}

/** Recommendation → complaint for the right department (mayor / admin). */
export async function createInsightWorkOrder(id: number): Promise<Complaint> {
  const { data } = await api.post<Complaint>(`/insights/recommendations/${id}/work-order`)
  return data
}
