import { useCallback, useEffect, useState } from 'react'
import { api, ApiError } from '@/lib/api'

function urlBase64ToUint8Array(base64String: string): Uint8Array {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4)
  const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/')
  const raw = window.atob(base64)
  const output = new Uint8Array(raw.length)
  for (let i = 0; i < raw.length; i += 1) output[i] = raw.charCodeAt(i)
  return output
}

export type PushState = 'unsupported' | 'unconfigured' | 'prompt' | 'granted' | 'denied' | 'subscribed'

export function usePush() {
  const supported =
    typeof window !== 'undefined' && 'serviceWorker' in navigator && 'PushManager' in window
  const [state, setState] = useState<PushState>(supported ? 'prompt' : 'unsupported')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const refresh = useCallback(async () => {
    if (!supported) {
      setState('unsupported')
      return
    }
    if (Notification.permission === 'denied') {
      setState('denied')
      return
    }
    try {
      const config = await api.notifications.pushConfig()
      if (!config.enabled || !config.public_key) {
        setState('unconfigured')
        return
      }
      const registration = await navigator.serviceWorker.ready
      const existing = await registration.pushManager.getSubscription()
      setState(existing ? 'subscribed' : Notification.permission === 'granted' ? 'granted' : 'prompt')
    } catch {
      setState('prompt')
    }
  }, [supported])

  useEffect(() => {
    void refresh()
  }, [refresh])

  const subscribe = useCallback(async () => {
    setBusy(true)
    setError(null)
    try {
      const config = await api.notifications.pushConfig()
      if (!config.enabled || !config.public_key) {
        setState('unconfigured')
        return
      }
      const permission = await Notification.requestPermission()
      if (permission !== 'granted') {
        setState(permission === 'denied' ? 'denied' : 'prompt')
        return
      }
      const registration = await navigator.serviceWorker.ready
      const subscription =
        (await registration.pushManager.getSubscription()) ??
        (await registration.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: urlBase64ToUint8Array(config.public_key),
        }))
      await api.notifications.subscribe(subscription.toJSON())
      setState('subscribed')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not enable push notifications')
    } finally {
      setBusy(false)
    }
  }, [])

  const unsubscribe = useCallback(async () => {
    setBusy(true)
    setError(null)
    try {
      const registration = await navigator.serviceWorker.ready
      const subscription = await registration.pushManager.getSubscription()
      if (subscription) {
        await api.notifications.unsubscribe(subscription.endpoint)
        await subscription.unsubscribe()
      }
      setState('prompt')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not disable push notifications')
    } finally {
      setBusy(false)
    }
  }, [])

  return { supported, state, error, busy, subscribe, unsubscribe, refresh }
}
