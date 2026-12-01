import type { ReactNode } from 'react'
import { motion } from 'framer-motion'
import { AlertTriangle, Loader2, ShieldCheck } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { toneClasses, stateMeta } from '@/lib/stateMeta'
import type { PortalStateName } from '@/lib/types'

export function BootScreen() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-5">
      <div className="relative">
        <div className="absolute inset-0 animate-breathe rounded-full bg-bloom-500/35 blur-2xl" />
        <div className="relative grid h-16 w-16 place-items-center rounded-2xl border border-bloom-400/30 bg-bloom-500/10">
          <ShieldCheck className="h-7 w-7 text-bloom-200" />
        </div>
      </div>
      <p className="text-sm text-slate-400">Loading secure session…</p>
    </div>
  )
}

export function Panel({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <motion.section
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, ease: [0.16, 1, 0.3, 1] }}
      className={`panel p-5 sm:p-6 ${className}`}
    >
      {children}
    </motion.section>
  )
}

export function SectionHeader({
  title,
  subtitle,
  action,
}: {
  title: string
  subtitle?: string
  action?: ReactNode
}) {
  return (
    <div className="mb-4 flex items-start justify-between gap-4">
      <div>
        <h2 className="text-lg font-semibold text-white">{title}</h2>
        {subtitle && <p className="mt-1 max-w-xl text-sm leading-relaxed text-slate-400">{subtitle}</p>}
      </div>
      {action}
    </div>
  )
}

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow?: string
  title: string
  description?: string
  actions?: ReactNode
}) {
  return (
    <header className="mb-6 flex flex-col gap-4 sm:mb-8 sm:flex-row sm:items-end sm:justify-between">
      <div>
        {eyebrow && <p className="label mb-2">{eyebrow}</p>}
        <h1 className="text-2xl font-semibold sm:text-[32px]">{title}</h1>
        {description && <p className="mt-2 max-w-2xl text-sm leading-relaxed text-slate-400">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  )
}

export function StateBadge({ state, size = 'md' }: { state: PortalStateName; size?: 'sm' | 'md' }) {
  const meta = stateMeta(state)
  const tone = toneClasses[meta.tone]
  return (
    <span className={`chip ${tone.border} ${tone.bg} ${tone.text} ${size === 'sm' ? 'text-[10px]' : ''}`}>
      <span className={`relative flex h-1.5 w-1.5`}>
        {(meta.tone === 'good' || meta.tone === 'active') && (
          <span className={`absolute inline-flex h-full w-full animate-ping rounded-full ${tone.dot} opacity-60`} />
        )}
        <span className={`relative inline-flex h-1.5 w-1.5 rounded-full ${tone.dot}`} />
      </span>
      {meta.label}
    </span>
  )
}

export function StatTile({
  label,
  value,
  hint,
  icon: Icon,
  accent = 'violet',
}: {
  label: string
  value: ReactNode
  hint?: string
  icon?: LucideIcon
  accent?: 'violet' | 'mint' | 'sky' | 'amber' | 'rose'
}) {
  const accents: Record<string, string> = {
    violet: 'from-bloom-500/25 text-bloom-200',
    mint: 'from-mint-500/20 text-mint-300',
    sky: 'from-ice-500/20 text-ice-300',
    amber: 'from-amber-500/20 text-amber-300',
    rose: 'from-rose-500/20 text-rose-300',
  }
  return (
    <div className="panel-tight group relative overflow-hidden p-4 transition-colors hover:border-white/[0.12]">
      <div className={`pointer-events-none absolute -right-10 -top-10 h-24 w-24 rounded-full bg-gradient-to-br ${accents[accent]} to-transparent blur-2xl`} />
      <div className="flex items-center justify-between">
        <p className="label">{label}</p>
        {Icon && <Icon className={`h-4 w-4 ${accents[accent].split(' ')[1]}`} />}
      </div>
      <div className="mt-2 font-display text-xl font-semibold tracking-tight text-white">{value}</div>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  )
}

export function Toggle({
  checked,
  onChange,
  label,
  description,
  disabled,
}: {
  checked: boolean
  onChange: (next: boolean) => void
  label: string
  description?: string
  disabled?: boolean
}) {
  return (
    <div className="flex items-start justify-between gap-4 py-3">
      <div className="min-w-0">
        <p className="text-sm font-medium text-white">{label}</p>
        {description && <p className="mt-0.5 text-xs leading-relaxed text-slate-500">{description}</p>}
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={label}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={`relative h-6 w-11 shrink-0 rounded-full border transition-colors disabled:opacity-40 ${
          checked ? 'border-bloom-400/50 bg-bloom-500' : 'border-white/[0.15] bg-ink-700'
        }`}
      >
        <motion.span
          layout
          transition={{ type: 'spring', stiffness: 500, damping: 32 }}
          className={`absolute top-0.5 rounded-full bg-white shadow ${checked ? 'left-[22px]' : 'left-0.5'}`}
          style={{ height: 18, width: 18 }}
        />
      </button>
    </div>
  )
}

export function Alert({
  tone = 'warn',
  title,
  children,
}: {
  tone?: 'warn' | 'bad' | 'good' | 'info'
  title: string
  children?: ReactNode
}) {
  const styles = {
    warn: 'border-amber-500/30 bg-amber-500/[0.07] text-amber-200',
    bad: 'border-rose-500/30 bg-rose-500/[0.07] text-rose-200',
    good: 'border-mint-500/30 bg-mint-500/[0.07] text-mint-200',
    info: 'border-sky-500/30 bg-sky-500/[0.07] text-sky-200',
  }[tone]
  const Icon = tone === 'good' ? ShieldCheck : AlertTriangle
  return (
    <div className={`flex gap-3 rounded-2xl border p-4 ${styles}`}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="min-w-0">
        <p className="text-sm font-semibold">{title}</p>
        {children && <div className="mt-1 text-sm leading-relaxed opacity-90">{children}</div>}
      </div>
    </div>
  )
}

export function Spinner({ className = '' }: { className?: string }) {
  return <Loader2 className={`h-4 w-4 animate-spin ${className}`} />
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
}: {
  icon: LucideIcon
  title: string
  description: string
  action?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-white/10 px-6 py-12 text-center">
      <div className="mb-4 grid h-12 w-12 place-items-center rounded-2xl border border-white/10 bg-white/[0.03]">
        <Icon className="h-5 w-5 text-slate-400" />
      </div>
      <p className="font-medium text-white">{title}</p>
      <p className="mt-1 max-w-sm text-sm leading-relaxed text-slate-500">{description}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}

export function Divider() {
  return <div className="h-px w-full bg-white/[0.06]" />
}
