import { api } from './client'
import type { ListResponse, Ward, WardBoundaries } from './types'

export async function getWards(): Promise<Ward[]> {
  const { data } = await api.get<ListResponse<Ward>>('/wards')
  return data.items
}

/** Official ward polygons (public, cached for the session). */
export async function getWardBoundaries(): Promise<WardBoundaries> {
  const { data } = await api.get<WardBoundaries>('/wards/boundaries')
  return data
}
