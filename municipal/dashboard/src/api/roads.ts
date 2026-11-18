import { api } from './client'
import type { Category, Complaint, Department, ListResponse } from './types'

/** Open complaints of the same problem on the same road (API.md §6.16) — suggestions only. */
export interface RoadGroup {
  road_key: string | null
  road_name: string | null
  category: Category
  department: Department
  /** Distance between the two furthest reports, metres */
  span_m: number
  /** Highest priority first */
  complaints: Complaint[]
}

export async function listRoadSuggestions(): Promise<RoadGroup[]> {
  const { data } = await api.get<ListResponse<RoadGroup>>('/staff/road-suggestions')
  return data.items
}

/** The officer's decision: `others` become reports of `mainId` (one work order). */
export async function mergeComplaints(mainId: number, others: number[], note: string): Promise<Complaint> {
  const { data } = await api.post<Complaint>(`/staff/complaints/${mainId}/merge`, {
    complaint_ids: others,
    note,
  })
  return data
}
