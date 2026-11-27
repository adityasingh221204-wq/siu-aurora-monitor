import { Navigate, Route, Routes } from 'react-router-dom'
import AppShell from '@/components/AppShell'
import { BootScreen } from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'
import DashboardPage from '@/pages/DashboardPage'
import HistoryPage from '@/pages/HistoryPage'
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
  if (!status.authenticated) return <LoginPage />

  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/result" element={<ResultPage />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/notifications" element={<NotificationsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/system" element={<SystemPage />} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </AppShell>
  )
}
