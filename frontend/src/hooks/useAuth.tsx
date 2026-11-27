import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { api } from '@/lib/api'
import type { AuthStatus, UserView } from '@/lib/types'

interface AuthContextValue {
  status: AuthStatus | null
  loading: boolean
  user: UserView | null
  refresh: () => Promise<void>
  login: (password: string) => Promise<void>
  setup: (input: {
    password: string
    setup_token: string
    display_name?: string
    email?: string
    prn?: string
    seat_number?: string
  }) => Promise<void>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus | null>(null)
  const [loading, setLoading] = useState(true)

  const refresh = useCallback(async () => {
    try {
      const next = await api.auth.status()
      setStatus(next)
    } catch {
      setStatus({ initialized: true, authenticated: false, setup_requires_token: true, user: null })
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void refresh()
  }, [refresh])

  const login = useCallback(async (password: string) => {
    await api.auth.login(password)
    await refresh()
  }, [refresh])

  const setup = useCallback<AuthContextValue['setup']>(async (input) => {
    await api.auth.setup(input)
    await refresh()
  }, [refresh])

  const logout = useCallback(async () => {
    try {
      await api.auth.logout()
    } finally {
      setStatus((prev) => (prev ? { ...prev, authenticated: false, user: null } : prev))
    }
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({ status, loading, user: status?.user ?? null, refresh, login, setup, logout }),
    [status, loading, refresh, login, setup, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside AuthProvider')
  return context
}
