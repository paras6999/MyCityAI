import { api } from './client'

/** Which municipal body this deployment serves (API.md §4.5). */
export interface CityInfo {
  key: string
  name: string
  name_mr: string
  town: string
  town_mr: string
  /** Complaint number prefix, e.g. "KGL" */
  code: string
  kind: 'corporation' | 'council'
  head_of_body: string
  member: string
  /** false = approximate prabhag map until the body gives its official one */
  wards_official: boolean
  has_road_map: boolean
  center: [number, number]
  zoom: number
}

export async function getCity(): Promise<CityInfo> {
  const { data } = await api.get<CityInfo>('/city')
  return data
}
