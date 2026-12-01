import type {
  AppReleaseInfo,
  AuthStatus,
  CheckResponse,
  ConfigResponse,
  DocumentView,
  HistoryItem,
  MonitoringStatus,
  NotificationView,
  ObservationView,
  ResultView,
  SystemStatus,
  UserView,
} from './types'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
    this.name = 'ApiError'
  }
}

function csrfToken(): string {
  const match = document.cookie.match(/(?:^|;\s*)siu_csrf=([^;]+)/)
  return match ? decodeURIComponent(match[1]) : ''
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const method = (options.method ?? 'GET').toUpperCase()
  const headers = new Headers(options.headers)
  if (options.body !== undefined) headers.set('Content-Type', 'application/json')
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) {
    headers.set('X-CSRF-Token', csrfToken())
  }

  let response: Response
  try {
    response = await fetch(path, {
      ...options,
      method,
      headers,
      credentials: 'include',
    })
  } catch {
    throw new ApiError(0, 'Network unavailable. Check your connection and try again.')
  }

  if (response.status === 204) return undefined as T

  const contentType = response.headers.get('content-type') ?? ''
  const payload = contentType.includes('application/json') ? await response.json() : await response.text()

  if (!response.ok) {
    let message = 'Request failed'
    if (typeof payload === 'string' && payload) message = payload
    else if (payload && typeof payload === 'object') {
      const detail = (payload as { detail?: unknown }).detail
      if (typeof detail === 'string') message = detail
      else if (Array.isArray(detail)) {
        message = detail
          .map((d) => (typeof d === 'object' && d && 'msg' in d ? String((d as { msg: string }).msg) : String(d)))
          .join('. ')
      }
    }
    throw new ApiError(response.status, message)
  }
  return payload as T
}

export const api = {
  auth: {
    status: () => request<AuthStatus>('/api/auth/status'),
    setup: (body: {
      password: string
      setup_token: string
      display_name?: string
      email?: string
      prn?: string
      seat_number?: string
    }) => request<{ user: UserView; configured: boolean }>('/api/auth/setup', { method: 'POST', body: JSON.stringify(body) }),
    login: (password: string) =>
      request<{ user: UserView }>('/api/auth/login', { method: 'POST', body: JSON.stringify({ password }) }),
    logout: () => request<{ ok: boolean }>('/api/auth/logout', { method: 'POST' }),
    resetPassword: (body: { setup_token: string; password: string }) =>
      request<{ ok: boolean; message: string }>('/api/auth/reset-password', {
        method: 'POST',
        body: JSON.stringify(body),
      }),
  },
  config: {
    get: () => request<ConfigResponse>('/api/config'),
    updateStudent: (body: Record<string, unknown>) =>
      request<{ changed: string[] }>('/api/config/student', { method: 'PUT', body: JSON.stringify(body) }),
    updateMonitoring: (body: Record<string, unknown>) =>
      request<{ monitoring: ConfigResponse['monitoring']; state: ConfigResponse['state'] }>('/api/config/monitoring', {
        method: 'PUT',
        body: JSON.stringify(body),
      }),
    changePassword: (current: string, next: string) =>
      request<{ ok: boolean }>('/api/config/password', {
        method: 'POST',
        body: JSON.stringify({ current_password: current, new_password: next }),
      }),
    revokeSessions: () => request<{ ok: boolean }>('/api/config/sessions/revoke', { method: 'POST' }),
    deleteData: (deleteResults: boolean) =>
      request<{ ok: boolean; deleted_results: number }>('/api/config/data', {
        method: 'DELETE',
        body: JSON.stringify({ confirmation: 'DELETE', delete_results: deleteResults, delete_notifications: true }),
      }),
  },
  monitoring: {
    status: () => request<MonitoringStatus>('/api/monitoring/status'),
    check: () => request<CheckResponse>('/api/monitoring/check', { method: 'POST' }),
    requestOtp: () => request<{ ok: boolean; expires_at: string; message: string | null }>('/api/monitoring/otp/request', { method: 'POST' }),
    submitOtp: (otp: string) =>
      request<CheckResponse>('/api/monitoring/otp/submit', { method: 'POST', body: JSON.stringify({ otp }) }),
  },
  results: {
    current: () => request<{ result: ResultView | null }>('/api/results/current'),
    list: () => request<{ results: ResultView[]; count: number }>('/api/results'),
    get: (id: string) => request<{ result: ResultView }>(`/api/results/${id}`),
    documentUrl: (doc: DocumentView) => doc.download_url,
  },
  notifications: {
    list: () => request<{ notifications: NotificationView[]; unread: number }>('/api/notifications'),
    markRead: (id?: string) =>
      request<{ updated: number; unread: number }>('/api/notifications/read', {
        method: 'POST',
        body: JSON.stringify({ notification_id: id ?? null }),
      }),
    pushConfig: () => request<{ enabled: boolean; public_key: string | null }>('/api/notifications/push/config'),
    subscribe: (subscription: PushSubscriptionJSON) =>
      request<{ ok: boolean; devices: number }>('/api/notifications/push/subscribe', {
        method: 'POST',
        body: JSON.stringify({
          endpoint: subscription.endpoint,
          keys: subscription.keys,
          user_agent: navigator.userAgent,
          label: /android/i.test(navigator.userAgent) ? 'Android device' : 'Browser',
        }),
      }),
    unsubscribe: (endpoint: string) =>
      request<{ ok: boolean; devices: number }>('/api/notifications/push/unsubscribe', {
        method: 'POST',
        body: JSON.stringify({ endpoint }),
      }),
    test: () => request<{ sent: number; devices: number }>('/api/notifications/push/test', { method: 'POST' }),
  },
  app: {
    release: () => request<AppReleaseInfo>('/api/app/release'),
  },
  health: () =>
    request<{ status: string; database: boolean; version: string; time: string }>('/api/health'),
  system: {
    status: () => request<SystemStatus>('/api/system/status'),
    history: (kind: 'all' | 'checks' | 'transitions' | 'audit' = 'all') =>
      request<{ items: HistoryItem[] }>(`/api/system/history?kind=${kind}&limit=80`),
    observations: () => request<{ observations: ObservationView[] }>('/api/system/observations'),
  },
}
