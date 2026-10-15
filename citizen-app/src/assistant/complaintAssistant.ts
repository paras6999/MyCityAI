// AI Complaint Assistant: frontend mock service.
//
// The backend has no text-only assistant endpoint. The closest one, POST /citizen/complaints/analyze
// (docs/API.md §5.1), needs a photo and GPS, saves nothing and returns neither a rewritten description
// nor a missing-information list. So this service is a rule-based stand-in with the same shape a real
// endpoint would need. When the backend gets one, replace the body of `analyzeComplaint` with a call
// through src/api/ and keep the `AssistantInput` / `AssistantResult` types unchanged.
import type { PriorityLevel } from '../api/types'
import type { IssueType } from '../lib/domain'

export interface AssistantInput {
  text: string
  hasPhoto: boolean
  hasLocation: boolean
  /** The citizen typed an address or landmark in the location step. */
  hasAddress: boolean
}

export type MissingInfo = 'location' | 'photo' | 'severity' | 'landmark'

export interface AssistantResult {
  category: IssueType
  priority: PriorityLevel
  improvedDescription: string
  missing: MissingInfo[]
  /** What the citizen should do next. */
  action: 'location' | 'photo' | 'details' | 'ready'
}

const MOCK_LATENCY_MS = 700

// English plus common Hindi / Marathi words (Devanagari), since citizens write in their own language.
const CATEGORY_KEYWORDS: Record<Exclude<IssueType, 'other'>, string[]> = {
  road: ['pothole', 'road', 'crack', 'speed breaker', 'asphalt', 'bike', 'two-wheeler', 'खड्डा', 'सड़क', 'रस्ता', 'रास्ता'],
  streetlight: ['streetlight', 'street light', 'lamp', 'light pole', 'dark', 'bulb', 'बत्ती', 'पथदिवा', 'दिवा', 'अंधेरा', 'अंधार'],
  water: ['water', 'tap', 'pipeline', 'pipe', 'leak', 'supply', 'पानी', 'नल', 'नळ', 'पाणी'],
  garbage: ['garbage', 'trash', 'waste', 'dump', 'dustbin', 'bin', 'litter', 'smell', 'कचरा', 'कूड़ा', 'घाण'],
  drainage: ['drain', 'drainage', 'sewage', 'sewer', 'gutter', 'manhole', 'overflow', 'नाली', 'गटार', 'सीवर'],
}

const CRITICAL_WORDS = ['fire', 'live wire', 'electric shock', 'electrocution', 'collapsed', 'accident', 'injured', 'flood', 'burst', 'open manhole', 'आग', 'करंट', 'दुर्घटना', 'अपघात']
const HIGH_WORDS = ['dangerous', 'danger', 'unsafe', 'risk', 'school', 'hospital', 'children', 'fall', 'falling', 'blocked', 'overflowing', 'no water', 'large', 'huge', 'big', 'खतरा', 'धोका', 'बड़ा', 'मोठा']
const LOW_WORDS = ['small', 'minor', 'slight', 'little', 'छोटा', 'लहान']
const SEVERITY_WORDS = [...CRITICAL_WORDS, ...HIGH_WORDS, ...LOW_WORDS, 'deep', 'wide', 'days', 'since', 'daily', 'every', 'many', 'difficulty', 'cannot', "can't", 'smell', 'broken', 'not working']
const LANDMARK_WORDS = ['near', 'opposite', 'behind', 'beside', 'next to', 'in front of', 'junction', 'chowk', 'square', 'school', 'college', 'hospital', 'temple', 'market', 'station', 'bus stop', 'society', 'colony', 'nagar', 'road', 'street', 'lane', 'पास', 'जवळ', 'समोर', 'चौक']

const IMPACT: Record<IssueType, string> = {
  road: 'This may be a safety risk for road users, especially two-wheelers. Please inspect and repair.',
  streetlight: 'The area is poorly lit, which may affect the safety of pedestrians and vehicles. Please inspect and restore the light.',
  water: 'This affects the water supply for nearby residents. Please inspect and resolve.',
  garbage: 'This is a hygiene and health concern for nearby residents. Please arrange collection and cleaning.',
  drainage: 'This may cause waterlogging and health risks. Please inspect and clear the drain.',
  other: 'Please inspect the issue and take the necessary action.',
}

const includesAny = (text: string, words: string[]) => words.some((w) => text.includes(w))
const countHits = (text: string, words: string[]) => words.filter((w) => text.includes(w)).length

export function suggestCategory(text: string): IssueType {
  let best: IssueType = 'other'
  let bestHits = 0
  for (const [category, words] of Object.entries(CATEGORY_KEYWORDS) as [Exclude<IssueType, 'other'>, string[]][]) {
    const hits = countHits(text, words)
    if (hits > bestHits) {
      best = category
      bestHits = hits
    }
  }
  return best
}

function suggestPriority(text: string): PriorityLevel {
  if (includesAny(text, CRITICAL_WORDS)) return 'critical'
  if (includesAny(text, HIGH_WORDS)) return 'high'
  if (includesAny(text, LOW_WORDS)) return 'low'
  return 'medium'
}

/** Turns the rough text into a clear complaint without changing what the citizen said. */
function improveDescription(raw: string, category: IssueType, priority: PriorityLevel): string {
  const cleaned = raw
    .trim()
    .replace(/\s+/g, ' ')
    .replace(/\bmy (college|school|house|home|office|area|colony|society)\b/gi, 'the $1')
    .replace(/\bi am\b/gi, 'a citizen is')
    .replace(/\bi\b/g, 'a citizen')
  const sentence = cleaned.charAt(0).toUpperCase() + cleaned.slice(1)
  const closed = /[.!?।]$/.test(sentence) ? sentence : `${sentence}.`
  const urgent = priority === 'critical' || priority === 'high' ? ' Urgent attention is requested.' : ''
  return `A citizen has reported the following issue: ${closed} ${IMPACT[category]}${urgent}`
}

export async function analyzeComplaint(input: AssistantInput): Promise<AssistantResult> {
  await new Promise((resolve) => setTimeout(resolve, MOCK_LATENCY_MS))
  const text = input.text.trim().toLowerCase()
  const words = text.split(/\s+/).filter(Boolean).length

  const category = suggestCategory(text)
  const priority = suggestPriority(text)

  const missing: MissingInfo[] = []
  if (!input.hasLocation) missing.push('location')
  if (!input.hasPhoto) missing.push('photo')
  if (words < 12 && !includesAny(text, SEVERITY_WORDS)) missing.push('severity')
  if (!input.hasAddress && !includesAny(text, LANDMARK_WORDS)) missing.push('landmark')

  const action: AssistantResult['action'] =
    missing.includes('location') ? 'location'
    : missing.includes('photo') ? 'photo'
    : missing.includes('severity') || missing.includes('landmark') ? 'details'
    : 'ready'

  return { category, priority, improvedDescription: improveDescription(input.text, category, priority), missing, action }
}
