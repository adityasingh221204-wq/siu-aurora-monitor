import { Navigate, Outlet, Route, Routes } from 'react-router-dom'
import AppShell from '@/components/AppShell'
import { BootScreen } from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'
import DashboardPage from '@/pages/DashboardPage'
import HistoryPage from '@/pages/HistoryPage'
import LandingPage from '@/pages/LandingPage'
import LoginPage from '@/pages/LoginPage'
import NotificationsPage from '@/pages/NotificationsPage'
import ResultPage from '@/pages/ResultPage'
import SettingsPage from '@/pages/SettingsPage'
import SetupPage from '@/pages/SetupPage'
import SystemPage from '@/pages/SystemPage'

export default function App() {
  const { status, loading } = useAuth()

  if (loading) return <BootScreen />
  if (!status) return <BootScreen />
  if (!status.initialized) return <SetupPage />

  const authenticated = status.authenticated

  return (
    <Routes>
      <Route path="/" element={authenticated ? <Navigate to="/dashboard" replace /> : <LandingPage />} />
      <Route path="/login" element={authenticated ? <Navigate to="/dashboard" replace /> : <LoginPage />} />

      <Route
        element={
          authenticated ? (
            <AppShell>
              <Outlet />
            </AppShell>
          ) : (
            <Navigate to="/" replace />
          )
        }
      >
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/result" element={<ResultPage />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/notifications" element={<NotificationsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/system" element={<SystemPage />} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Route>
    </Routes>
  )
}
