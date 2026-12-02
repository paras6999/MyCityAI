import { useEffect, useState } from 'react'
import { authApi } from '../api/auth'

// Wards hardly ever change: load them once per app start and share them between all cards.
let cache: Promise<Map<number, string>> | null = null

function loadWards(): Promise<Map<number, string>> {
  cache ??= authApi
    .wards()
    .then((r) => new Map(r.items.map((w) => [w.id, w.name] as [number, string])))
    .catch((e: unknown) => {
      cache = null // try again next time
      throw e
    })
  return cache
}

/** Ward id → name, for showing the ward instead of raw map coordinates when there is no address. */
export function useWardNames(): Map<number, string> {
  const [names, setNames] = useState<Map<number, string>>(() => new Map())
  useEffect(() => {
    let alive = true
    loadWards()
      .then((m) => {
        if (alive) setNames(m)
      })
      .catch(() => undefined)
    return () => {
      alive = false
    }
  }, [])
  return names
}
