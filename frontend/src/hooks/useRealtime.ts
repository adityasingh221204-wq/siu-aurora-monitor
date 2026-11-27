import { useEffect, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'

/**
 * Subscribes to the backend event bus so a change made on one device appears on
 * the other. Every event invalidates the relevant queries; the backend stays the
 * single source of truth.
 */
export function useRealtime(enabled: boolean) {
  const queryClient = useQueryClient()
  const [connected, setConnected] = useState(false)
  const attempts = useRef(0)
  const timer = useRef<number | null>(null)

  useEffect(() => {
    if (!enabled) return
    let closed = false
    let socket: WebSocket | null = null

    const connect = () => {
      if (closed) return
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
      socket = new WebSocket(`${protocol}//${window.location.host}/api/ws`)

      socket.onopen = () => {
        attempts.current = 0
        setConnected(true)
        void queryClient.invalidateQueries()
      }

      socket.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data) as { event?: string }
          if (payload.event && payload.event !== 'ping' && payload.event !== 'connected') {
            void queryClient.invalidateQueries()
          }
        } catch {
          // ignore malformed frames
        }
      }

      socket.onclose = () => {
        setConnected(false)
        if (closed) return
        attempts.current += 1
        const delay = Math.min(1000 * 2 ** Math.min(attempts.current, 5), 20000)
        timer.current = window.setTimeout(connect, delay)
      }

      socket.onerror = () => {
        socket?.close()
      }
    }

    connect()

    return () => {
      closed = true
      if (timer.current) window.clearTimeout(timer.current)
      socket?.close()
    }
  }, [enabled, queryClient])

  return { connected }
}
