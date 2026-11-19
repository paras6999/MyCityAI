import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

import { API_URL, tokenStore, type Alert } from './api'

const WS_URL = API_URL.replace(/^http/, 'ws').replace(/\/api\/v1\/?$/, '/ws/alerts')

/** Live alerts (WS /ws/alerts): refreshes lists and returns the latest new alert for a banner. */
export function useLiveAlerts() {
  const queryClient = useQueryClient()
  const [latest, setLatest] = useState<Alert | null>(null)
  const [live, setLive] = useState(false)

  useEffect(() => {
    let socket: WebSocket | null = null
    let retry: number | undefined
    let ping: number | undefined
    let closed = false

    function connect() {
      const token = tokenStore.get()
      if (!token) return
      socket = new WebSocket(`${WS_URL}?token=${encodeURIComponent(token)}`)
      socket.onopen = () => {
        setLive(true)
        ping = window.setInterval(() => socket?.readyState === WebSocket.OPEN && socket.send('ping'), 25000)
      }
      socket.onmessage = (message) => {
        const { event, data } = JSON.parse(message.data) as { event: string; data: Alert }
        queryClient.invalidateQueries({ queryKey: ['alerts'] })
        if (event.startsWith('evidence')) queryClient.invalidateQueries({ queryKey: ['evidence'] })
        if (event.startsWith('road')) queryClient.invalidateQueries({ queryKey: ['closures'] })
        if (event === 'alert.created') setLatest(data)
      }
      socket.onclose = () => {
        setLive(false)
        window.clearInterval(ping)
        if (!closed) retry = window.setTimeout(connect, 3000)
      }
    }
    connect()
    return () => {
      closed = true
      window.clearTimeout(retry)
      window.clearInterval(ping)
      socket?.close()
    }
  }, [queryClient])

  return { latest, dismiss: () => setLatest(null), live }
}
