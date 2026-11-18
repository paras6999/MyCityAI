import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'

import { getCity } from '../api/city'

const FALLBACK_CENTER: [number, number] = [16.703, 74.243]

/** The deployment's municipal body; cached for the session. `name` follows the UI language. */
export function useCity() {
  const { i18n } = useTranslation()
  const { data } = useQuery({ queryKey: ['city'], queryFn: getCity, staleTime: Infinity })
  const marathi = i18n.language.startsWith('mr')
  return {
    city: data,
    name: data ? (marathi ? data.name_mr : data.name) : '',
    center: data?.center ?? FALLBACK_CENTER,
    zoom: data?.zoom ?? 12,
  }
}
