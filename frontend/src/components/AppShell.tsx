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
  Sparkles,
  X,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { api } from '@/lib/api'
import { useAuth } from '@/hooks/useAuth'
import { useRealtime } from '@/hooks/useRealtime'
import StarField from '@/components/StarField'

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
    <div className="relative min-h-screen">
      {/* Ambient depth behind the whole app */}
      <div className="pointer-events-none fixed inset-0 -z-10">
        <div className="absolute inset-0 bg-aurora opacity-80" />
        <div className="absolute inset-0 opacity-60">
          <StarField density={70} />
        </div>
        <div className="absolute inset-0 grain" />
        <div className="arc-ring -left-40 top-[18%] h-[520px] w-[520px] opacity-25" />
        <div className="arc-ring -right-52 bottom-[6%] h-[620px] w-[620px] opacity-20" />
      </div>

      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[264px] flex-col border-r border-white/[0.07] bg-ink-900/50 px-4 py-6 backdrop-blur-2xl lg:flex">
        <div className="pointer-events-none absolute inset-x-0 top-0 h-40 bg-[radial-gradient(120%_100%_at_50%_0%,rgba(240,80,159,0.22),transparent_70%)]" />
        <Brand />

        <nav className="mt-8 flex flex-1 flex-col gap-1.5" aria-label="Primary">
          {NAV.map((item) => (
            <SidebarLink key={item.to} item={item} badge={item.to === '/notifications' ? unread : 0} />
          ))}
        </nav>

        <div className="mt-4 space-y-3">
          <div className="flex items-center gap-2 rounded-2xl border border-white/[0.08] bg-white/[0.04] px-3 py-2.5 backdrop-blur-xl">
            <span className="relative flex h-1.5 w-1.5">
              {connected && <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-mint-400 opacity-60" />}
              <span className={`relative inline-flex h-1.5 w-1.5 rounded-full ${connected ? 'bg-mint-400' : 'bg-amber-400'}`} />
            </span>
            <span className="text-[11px] text-slate-300">{connected ? 'Live sync connected' : 'Reconnecting…'}</span>
          </div>
          <button onClick={handleLogout} className="btn-ghost w-full justify-start text-sm">
            <LogOut className="h-4 w-4" />
            Sign out
          </button>
        </div>
      </aside>

      {/* Mobile top bar */}
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-white/[0.07] bg-ink-900/70 px-4 py-3 backdrop-blur-2xl lg:hidden">
        <Brand compact />
        <div className="flex items-center gap-2">
          <NavLink
            to="/notifications"
            className="relative grid h-9 w-9 place-items-center rounded-full border border-white/[0.12] bg-white/[0.05] backdrop-blur-xl"
            aria-label="Notifications"
          >
            <Bell className="h-4 w-4 text-slate-200" />
            {unread > 0 && (
              <span className="absolute -right-1 -top-1 grid h-4 min-w-4 place-items-center rounded-full bg-bloom-500 px-1 text-[10px] font-bold text-white shadow-bloom">
                {unread > 9 ? '9+' : unread}
              </span>
            )}
          </NavLink>
          <button
            onClick={() => setMenuOpen(true)}
            className="grid h-9 w-9 place-items-center rounded-full border border-white/[0.12] bg-white/[0.05] backdrop-blur-xl"
            aria-label="Open menu"
          >
            <Menu className="h-4 w-4 text-slate-200" />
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
            className="absolute inset-y-0 right-0 w-[84%] max-w-xs border-l border-white/10 bg-ink-900/95 p-5 backdrop-blur-2xl"
          >
            <div className="flex items-center justify-between">
              <p className="font-display text-sm font-semibold text-white">Menu</p>
              <button
                onClick={() => setMenuOpen(false)}
                aria-label="Close menu"
                className="grid h-8 w-8 place-items-center rounded-full border border-white/[0.12]"
              >
                <X className="h-4 w-4 text-slate-200" />
              </button>
            </div>
            <nav className="mt-6 space-y-1.5">
              {NAV.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  onClick={() => setMenuOpen(false)}
                  className={({ isActive }) =>
                    `flex items-center gap-3 rounded-2xl px-3 py-3 text-sm font-medium transition ${
                      isActive
                        ? 'border border-bloom-400/30 bg-bloom-500/15 text-white'
                        : 'border border-transparent text-slate-300 hover:bg-white/[0.05]'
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

      <main className="relative mx-auto min-h-screen w-full max-w-6xl px-4 pb-32 pt-5 sm:px-6 lg:pb-10 lg:pl-[296px] lg:pr-8">
        <motion.div
          key={location.pathname}
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.32, ease: [0.16, 1, 0.3, 1] }}
        >
          {children}
        </motion.div>
      </main>

      {/* Floating mobile navigation */}
      <nav
        className="fixed inset-x-3 bottom-3 z-30 rounded-[26px] border border-white/[0.12] bg-ink-900/80 pb-safe shadow-depth backdrop-blur-2xl lg:hidden"
        aria-label="Primary mobile"
      >
        <div className="mx-auto flex max-w-md items-stretch justify-between px-1.5 pt-1">
          {NAV.slice(0, 5).map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `relative flex flex-1 flex-col items-center gap-1 rounded-2xl px-1 py-2.5 text-[10px] font-medium transition ${
                  isActive ? 'text-bloom-200' : 'text-slate-500'
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <span className="relative">
                    <item.icon
                      className={`h-5 w-5 ${isActive ? 'drop-shadow-[0_0_12px_rgba(255,122,182,0.85)]' : ''}`}
                    />
                    {item.to === '/notifications' && unread > 0 && (
                      <span className="absolute -right-2 -top-1 h-1.5 w-1.5 rounded-full bg-bloom-400" />
                    )}
                  </span>
                  <span>{item.short}</span>
                  {isActive && (
                    <span className="absolute -top-px h-0.5 w-7 rounded-full bg-bloom-sheen shadow-bloom" />
                  )}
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
        `group relative flex items-center gap-3 rounded-2xl px-3 py-2.5 text-sm font-medium transition-all duration-200 ${
          isActive
            ? 'bg-gradient-to-r from-bloom-500/25 via-violet-500/15 to-transparent text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.12)]'
            : 'text-slate-400 hover:bg-white/[0.05] hover:text-slate-100'
        }`
      }
    >
      {({ isActive }) => (
        <>
          {isActive && (
            <span className="absolute left-0 top-1/2 h-6 w-[3px] -translate-y-1/2 rounded-full bg-bloom-sheen shadow-bloom" />
          )}
          <item.icon className={`h-4 w-4 ${isActive ? 'text-bloom-200' : ''}`} />
          <span className="flex-1">{item.label}</span>
          {badge > 0 && (
            <span className="rounded-full bg-bloom-500 px-1.5 py-0.5 text-[10px] font-bold text-white shadow-bloom">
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
    <div className="flex items-center gap-3">
      <div className="relative grid h-10 w-10 place-items-center rounded-2xl bg-bloom-sheen shadow-glow">
        <span className="absolute inset-[1px] rounded-[14px] bg-[radial-gradient(120%_90%_at_30%_10%,rgba(255,255,255,0.5),transparent_55%)]" />
        <Sparkles className="relative h-[18px] w-[18px] text-white drop-shadow" />
      </div>
      <div className="leading-tight">
        <p className="font-display text-sm font-semibold tracking-tight text-white">SIU Aurora</p>
        {!compact && <p className="text-[10px] uppercase tracking-[0.22em] text-bloom-200/60">Result intelligence</p>}
      </div>
    </div>
  )
}
