import { useState } from 'react'
import { motion } from 'framer-motion'
import { ArrowRight, Lock, ShieldCheck, Sparkles } from 'lucide-react'
import Hero3D from '@/components/Hero3D'
import StarField from '@/components/StarField'
import { Spinner } from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'
import { ApiError } from '@/lib/api'

export default function LoginPage() {
  const { login } = useAuth()
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await login(password)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Sign in failed')
      setPassword('')
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout
      title="Welcome back"
      subtitle="Your private monitor for Symbiosis International University examination results."
    >
      <form onSubmit={submit} className="space-y-4">
        <div>
          <label htmlFor="password" className="label mb-2 block">
            Access password
          </label>
          <div className="relative">
            <Lock className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
            <input
              id="password"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              className="field pl-11"
              placeholder="Enter your password"
              autoComplete="current-password"
              autoFocus
              required
            />
          </div>
        </div>

        {error && (
          <p role="alert" className="rounded-2xl border border-rose-500/25 bg-rose-500/10 px-3.5 py-2.5 text-sm text-rose-200">
            {error}
          </p>
        )}

        <button type="submit" disabled={busy || !password} className="btn-primary w-full py-3.5">
          {busy ? <Spinner /> : <ShieldCheck className="h-4 w-4" />}
          Unlock monitor
          {!busy && <ArrowRight className="h-4 w-4" />}
        </button>
      </form>

      <p className="mt-6 text-center text-xs leading-relaxed text-slate-500">
        Sessions are protected by an encrypted, HTTP-only cookie. Repeated failures trigger a temporary lockout.
      </p>
    </AuthLayout>
  )
}

export function AuthLayout({
  title,
  subtitle,
  children,
}: {
  title: string
  subtitle: string
  children: React.ReactNode
}) {
  return (
    <div className="relative min-h-screen overflow-hidden">
      <div className="pointer-events-none fixed inset-0 -z-10">
        <div className="absolute inset-0 bg-aurora" />
        <div className="absolute inset-0 opacity-70">
          <StarField density={90} />
        </div>
        <div className="absolute inset-0 grain" />
        <div className="arc-ring -left-32 top-[58%] h-[520px] w-[520px] opacity-30" />
        <div className="arc-ring -right-24 -top-24 h-[420px] w-[420px] opacity-20" />
      </div>

      <div className="relative mx-auto grid min-h-screen max-w-6xl items-center gap-12 px-5 py-10 lg:grid-cols-[1fr_1.02fr] lg:px-8">
        <motion.div
          initial={{ opacity: 0, y: 18 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6, ease: [0.16, 1, 0.3, 1] }}
          className="w-full max-w-md"
        >
          <div className="mb-9 flex items-center gap-3">
            <span className="relative grid h-11 w-11 place-items-center rounded-2xl bg-bloom-sheen shadow-glow">
              <span className="absolute inset-[1px] rounded-[15px] bg-[radial-gradient(120%_90%_at_30%_10%,rgba(255,255,255,0.55),transparent_58%)]" />
              <Sparkles className="relative h-5 w-5 text-white" />
            </span>
            <div>
              <p className="font-display text-sm font-semibold tracking-tight text-white">SIU Aurora</p>
              <p className="text-[10px] uppercase tracking-[0.22em] text-bloom-200/60">Private · Single owner</p>
            </div>
          </div>

          <h1 className="font-display text-3xl font-semibold leading-tight sm:text-[42px]">{title}</h1>
          <p className="mt-3 max-w-sm text-sm leading-relaxed text-slate-400">{subtitle}</p>

          <div className="panel mt-9 p-7">{children}</div>
        </motion.div>

        <div className="relative hidden h-[560px] lg:block">
          <Hero3D className="h-full w-full" />
          <div className="absolute inset-x-10 bottom-4 rounded-[26px] border border-white/[0.12] bg-ink-900/60 p-5 shadow-depth backdrop-blur-2xl">
            <p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-bloom-200/70">Cloud monitoring</p>
            <p className="mt-1.5 text-sm leading-relaxed text-slate-300">
              Checks run on the server every five minutes — no laptop, phone or browser needs to stay open.
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
