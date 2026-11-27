import { useState } from 'react'
import type { ReactNode } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { motion } from 'framer-motion'
import {
  Activity,
  Bell,
  GraduationCap,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Settings,
  ShieldCheck,
  X,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { api } from '@/lib/api'
import { useAuth } from '@/hooks/useAuth'
import { useRealtime } from '@/hooks/useRealtime'

interface NavItem {
  to: string
  label: string
  short: string
  icon: LucideIcon
}

const NAV: NavItem[] = [
  { to: '/dashboard', label: 'Dashboard', short: 'Home', icon: LayoutDashboard },
  { to: '/result', label: 'Result', short: 'Result', icon: GraduationCap },
  { to: '/history', label: 'Monitoring History', short: 'History', icon: History },
  { to: '/notifications', label: 'Notifications', short: 'Alerts', icon: Bell },
  { to: '/settings', label: 'Settings', short: 'Settings', icon: Settings },
  { to: '/system', label: 'System Status', short: 'System', icon: Activity },
]

export default function AppShell({ children }: { children: ReactNode }) {
  const { logout } = useAuth()
  const [menuOpen, setMenuOpen] = useState(false)
  const { connected } = useRealtime(true)
  const navigate = useNavigate()
  const location = useLocation()

  const notifications = useQuery({
    queryKey: ['notifications'],
    queryFn: api.notifications.list,
    refetchInterval: 60_000,
  })
  const unread = notifications.data?.unread ?? 0

  const handleLogout = async () => {
    await logout()
    navigate('/')
  }

  return (
    <div className="min-h-screen">
      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[248px] flex-col border-r border-white/[0.06] bg-ink-950/70 px-4 py-6 backdrop-blur-xl lg:flex">
        <Brand />

        <nav className="mt-8 flex flex-1 flex-col gap-1" aria-label="Primary">
          {NAV.map((item) => (
            <SidebarLink key={item.to} item={item} badge={item.to === '/notifications' ? unread : 0} />
          ))}
        </nav>

        <div className="mt-4 space-y-3">
          <div className="flex items-center gap-2 rounded-xl border border-white/[0.06] bg-white/[0.02] px-3 py-2">
            <span className={`h-1.5 w-1.5 rounded-full ${connected ? 'bg-mint-400' : 'bg-amber-400'}`} />
            <span className="text-[11px] text-slate-400">{connected ? 'Live sync connected' : 'Reconnecting…'}</span>
          </div>
          <button onClick={handleLogout} className="btn-ghost w-full justify-start text-sm text-slate-300">
            <LogOut className="h-4 w-4" />
            Sign out
          </button>
        </div>
      </aside>

      {/* Mobile top bar */}
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-white/[0.06] bg-ink-950/85 px-4 py-3 backdrop-blur-xl lg:hidden">
        <Brand compact />
        <div className="flex items-center gap-2">
          <NavLink
            to="/notifications"
            className="relative grid h-9 w-9 place-items-center rounded-xl border border-white/10 bg-white/[0.03]"
            aria-label="Notifications"
          >
            <Bell className="h-4 w-4 text-slate-300" />
            {unread > 0 && (
              <span className="absolute -right-1 -top-1 grid h-4 min-w-4 place-items-center rounded-full bg-violet-500 px-1 text-[10px] font-bold text-white">
                {unread > 9 ? '9+' : unread}
              </span>
            )}
          </NavLink>
          <button
            onClick={() => setMenuOpen(true)}
            className="grid h-9 w-9 place-items-center rounded-xl border border-white/10 bg-white/[0.03]"
            aria-label="Open menu"
          >
            <Menu className="h-4 w-4 text-slate-300" />
          </button>
        </div>
      </header>

      {menuOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 bg-black/70 backdrop-blur-sm" onClick={() => setMenuOpen(false)} />
          <motion.div
            initial={{ x: '100%' }}
            animate={{ x: 0 }}
            transition={{ type: 'spring', stiffness: 380, damping: 34 }}
            className="absolute inset-y-0 right-0 w-[82%] max-w-xs border-l border-white/10 bg-ink-900 p-5"
          >
            <div className="flex items-center justify-between">
              <p className="font-display text-sm font-semibold text-white">Menu</p>
              <button onClick={() => setMenuOpen(false)} aria-label="Close menu" className="grid h-8 w-8 place-items-center rounded-lg border border-white/10">
                <X className="h-4 w-4 text-slate-300" />
              </button>
            </div>
            <nav className="mt-6 space-y-1">
              {NAV.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  onClick={() => setMenuOpen(false)}
                  className={({ isActive }) =>
                    `flex items-center gap-3 rounded-xl px-3 py-3 text-sm font-medium transition ${
                      isActive ? 'bg-violet-500/15 text-violet-200' : 'text-slate-300 hover:bg-white/[0.04]'
                    }`
                  }
                >
                  <item.icon className="h-4 w-4" />
                  {item.label}
                </NavLink>
              ))}
            </nav>
            <button onClick={handleLogout} className="btn-ghost mt-6 w-full justify-start">
              <LogOut className="h-4 w-4" /> Sign out
            </button>
          </motion.div>
        </div>
      )}

      <main className="mx-auto min-h-screen w-full max-w-6xl px-4 pb-28 pt-5 sm:px-6 lg:pb-10 lg:pl-[280px] lg:pr-8">
        <motion.div
          key={location.pathname}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
        >
          {children}
        </motion.div>
      </main>

      {/* Mobile bottom navigation */}
      <nav
        className="fixed inset-x-0 bottom-0 z-30 border-t border-white/[0.07] bg-ink-950/95 pb-safe backdrop-blur-xl lg:hidden"
        aria-label="Primary mobile"
      >
        <div className="mx-auto flex max-w-md items-stretch justify-between px-1.5">
          {NAV.slice(0, 5).map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `relative flex flex-1 flex-col items-center gap-1 rounded-xl px-1 py-2.5 text-[10px] font-medium transition ${
                  isActive ? 'text-violet-300' : 'text-slate-500'
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <span className="relative">
                    <item.icon className={`h-5 w-5 ${isActive ? 'drop-shadow-[0_0_10px_rgba(144,97,255,0.7)]' : ''}`} />
                    {item.to === '/notifications' && unread > 0 && (
                      <span className="absolute -right-2 -top-1 h-1.5 w-1.5 rounded-full bg-violet-400" />
                    )}
                  </span>
                  <span>{item.short}</span>
                  {isActive && <span className="absolute -top-px h-0.5 w-8 rounded-full bg-violet-400" />}
                </>
              )}
            </NavLink>
          ))}
        </div>
      </nav>
    </div>
  )
}

function SidebarLink({ item, badge }: { item: NavItem; badge: number }) {
  return (
    <NavLink
      to={item.to}
      className={({ isActive }) =>
        `group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${
          isActive ? 'bg-violet-500/[0.14] text-white' : 'text-slate-400 hover:bg-white/[0.04] hover:text-slate-200'
        }`
      }
    >
      {({ isActive }) => (
        <>
          {isActive && <span className="absolute left-0 top-1/2 h-5 w-0.5 -translate-y-1/2 rounded-full bg-violet-400" />}
          <item.icon className="h-4 w-4" />
          <span className="flex-1">{item.label}</span>
          {badge > 0 && (
            <span className="rounded-full bg-violet-500 px-1.5 py-0.5 text-[10px] font-bold text-white">
              {badge > 9 ? '9+' : badge}
            </span>
          )}
        </>
      )}
    </NavLink>
  )
}

function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <div className="relative grid h-9 w-9 place-items-center rounded-xl bg-violet-sheen shadow-glow">
        <ShieldCheck className="h-[18px] w-[18px] text-white" />
      </div>
      <div className="leading-tight">
        <p className="font-display text-sm font-semibold tracking-tight text-white">SIU Monitor</p>
        {!compact && <p className="text-[10px] uppercase tracking-[0.18em] text-slate-500">Result intelligence</p>}
      </div>
    </div>
  )
}
