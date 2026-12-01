import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { motion } from 'framer-motion'
import {
  Activity,
  ArrowRight,
  BellRing,
  CheckCircle2,
  Cloud,
  Download,
  FileCheck2,
  GraduationCap,
  History,
  Lock,
  MonitorSmartphone,
  ShieldCheck,
  Smartphone,
  Sparkles,
  Timer,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import Hero3D from '@/components/Hero3D'
import { api } from '@/lib/api'
import { useAuth } from '@/hooks/useAuth'
import { useInstallPrompt } from '@/hooks/useInstallPrompt'

const FEATURES: { icon: LucideIcon; title: string; body: string; accent: string }[] = [
  {
    icon: Timer,
    title: 'Checks every 5 minutes',
    body: 'A server-side worker probes the official SIU result portal on a fixed interval — 288 checks a day — with no laptop, phone or tab left open.',
    accent: 'text-violet-300',
  },
  {
    icon: Activity,
    title: 'Explicit state machine',
    body: 'Every response is classified — not declared, seat required, feedback pending, OTP required, result available — instead of guessing from one opaque string.',
    accent: 'text-mint-400',
  },
  {
    icon: BellRing,
    title: 'Alerts only on real change',
    body: 'Push and in-app notifications fire on meaningful transitions, deduplicated by state and check, so you are never woken by the same “not declared” twice.',
    accent: 'text-amber-400',
  },
  {
    icon: FileCheck2,
    title: 'Documents kept immediately',
    body: 'The portal deletes its result file about a minute after it is viewed. Any official page or PDF is persisted to private storage the moment it is fetched.',
    accent: 'text-sky-400',
  },
  {
    icon: Lock,
    title: 'Your PRN stays encrypted',
    body: 'PRN and seat number are encrypted at rest with Fernet, shown only masked in the UI, and never placed in a URL, a log line or a push payload.',
    accent: 'text-mint-400',
  },
  {
    icon: History,
    title: 'Full audit trail',
    body: 'Every check, state transition and account event is recorded with its evidence, so a quiet day and a broken day never look the same.',
    accent: 'text-violet-300',
  },
]

const STEPS = [
  {
    title: 'The worker asks the portal',
    body: 'On each interval the monitor submits your PRN to the official result endpoint and stores the exact response body it received.',
  },
  {
    title: 'The response is classified',
    body: 'Signatures are matched against the portal’s real markup. An unfamiliar body becomes UNKNOWN_PORTAL_STATE — it is never silently read as “not declared”.',
  },
  {
    title: 'You are told, once',
    body: 'Only a genuine transition produces a notification, and it is deduplicated per state so repeat checks stay quiet.',
  },
  {
    title: 'The real result is retrieved',
    body: 'When a declared result appears, the app walks the portal’s own workflow — seat number, feedback, OTP — and saves the official document when the university releases it.',
  },
]

export default function LandingPage() {
  const { status } = useAuth()
  const { platform, state: installState, install } = useInstallPrompt()
  const [installNote, setInstallNote] = useState<string | null>(null)

  const release = useQuery({ queryKey: ['app-release'], queryFn: api.app.release, staleTime: 300_000 })
  const health = useQuery({ queryKey: ['health'], queryFn: api.health, refetchInterval: 60_000, retry: 0 })

  useEffect(() => {
    if (window.location.hash === '#get-the-app') {
      document.getElementById('get-the-app')?.scrollIntoView({ behavior: 'smooth' })
    }
  }, [])

  const handleInstall = async () => {
    const outcome = await install()
    if (outcome === 'accepted') setInstallNote('Installed. Open it from your home screen.')
    else if (outcome === 'dismissed') setInstallNote('Install dismissed — you can start it again from the browser menu.')
    else setInstallNote('Your browser has not offered an install prompt yet. Use the steps below.')
  }

  const apk = release.data?.android ?? null
  const online = health.data?.status === 'ok'

  return (
    <div className="relative min-h-screen overflow-hidden">
      <div className="pointer-events-none absolute inset-0 bg-aurora" />
      <div className="pointer-events-none absolute inset-0 grain" />

      <header className="relative z-10 mx-auto flex max-w-6xl items-center justify-between px-5 py-6 lg:px-8">
        <div className="flex items-center gap-3">
          <div className="grid h-10 w-10 place-items-center rounded-xl bg-violet-sheen shadow-glow">
            <ShieldCheck className="h-5 w-5 text-white" />
          </div>
          <div>
            <p className="font-display text-sm font-semibold tracking-tight text-white">SIU Result Monitor</p>
            <p className="text-[10px] uppercase tracking-[0.2em] text-slate-500">Private · Single owner</p>
          </div>
        </div>
        <nav className="hidden items-center gap-6 text-sm text-slate-400 md:flex">
          <a href="#features" className="transition-colors hover:text-white">Features</a>
          <a href="#how-it-works" className="transition-colors hover:text-white">How it works</a>
          <a href="#get-the-app" className="transition-colors hover:text-white">Get the app</a>
        </nav>
        <Link to={status?.authenticated ? '/dashboard' : '/login'} className="btn-ghost text-sm">
          {status?.authenticated ? 'Dashboard' : 'Sign in'}
          <ArrowRight className="h-4 w-4" />
        </Link>
      </header>

      <main className="relative z-10">
        <section className="mx-auto grid max-w-6xl items-center gap-10 px-5 pb-10 pt-8 lg:grid-cols-[1.05fr_1fr] lg:px-8 lg:pt-14">
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.55, ease: [0.16, 1, 0.3, 1] }}
          >
            <span className="chip border-violet-400/25 bg-violet-500/10 text-violet-200">
              <span className="relative flex h-1.5 w-1.5">
                <span className={`absolute inline-flex h-full w-full rounded-full ${online ? 'animate-ping bg-mint-400 opacity-70' : 'bg-slate-500'}`} />
                <span className={`relative inline-flex h-1.5 w-1.5 rounded-full ${online ? 'bg-mint-400' : 'bg-slate-500'}`} />
              </span>
              {online ? 'Monitoring service online' : health.isLoading ? 'Contacting service…' : 'Service unreachable'}
            </span>

            <h1 className="mt-5 text-balance text-4xl font-semibold leading-[1.05] sm:text-5xl lg:text-[56px]">
              Know the moment your SIU result is declared.
            </h1>
            <p className="mt-5 max-w-xl text-base leading-relaxed text-slate-400">
              A private monitor for the official Symbiosis International University result portal. It runs in the
              cloud, checks on a schedule, tells you when something genuinely changes, and keeps the official
              document the university releases.
            </p>

            <div className="mt-7 flex flex-wrap items-center gap-3">
              <Link to={status?.authenticated ? '/dashboard' : '/login'} className="btn-primary px-5 py-3">
                <ShieldCheck className="h-4 w-4" />
                {status?.authenticated ? 'Open dashboard' : 'Sign in to monitor'}
                <ArrowRight className="h-4 w-4" />
              </Link>
              <a href="#get-the-app" className="btn-ghost px-5 py-3">
                <Smartphone className="h-4 w-4" />
                Get the app
              </a>
            </div>

            <dl className="mt-8 grid max-w-lg grid-cols-3 gap-3">
              {[
                { k: 'Interval', v: '5 min' },
                { k: 'Checks / day', v: '288' },
                { k: 'Accounts', v: '1' },
              ].map((item) => (
                <div key={item.k} className="panel-tight px-3 py-3">
                  <dt className="label">{item.k}</dt>
                  <dd className="mt-1 font-display text-lg font-semibold text-white">{item.v}</dd>
                </div>
              ))}
            </dl>
          </motion.div>

          <div className="relative h-[360px] lg:h-[520px]">
            <Hero3D className="h-full w-full" />
          </div>
        </section>

        <section id="features" className="mx-auto max-w-6xl px-5 py-14 lg:px-8">
          <p className="label">What this system does</p>
          <h2 className="mt-2 max-w-2xl text-2xl font-semibold sm:text-3xl">
            Built around the portal’s real behaviour, not a mock-up of it.
          </h2>
          <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((feature, index) => (
              <motion.article
                key={feature.title}
                initial={{ opacity: 0, y: 12 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true, margin: '-40px' }}
                transition={{ duration: 0.4, delay: index * 0.04 }}
                className="panel p-5"
              >
                <feature.icon className={`h-5 w-5 ${feature.accent}`} />
                <h3 className="mt-3 text-base font-semibold text-white">{feature.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-400">{feature.body}</p>
              </motion.article>
            ))}
          </div>
        </section>

        <section id="how-it-works" className="mx-auto max-w-6xl px-5 py-10 lg:px-8">
          <div className="panel p-6 sm:p-8">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <p className="label">The monitoring loop</p>
                <h2 className="mt-2 text-2xl font-semibold">Four steps, every interval</h2>
              </div>
              <span className="chip border-white/10 bg-white/[0.04] text-slate-300">
                <Cloud className="h-3 w-3" />
                Runs on the server
              </span>
            </div>
            <ol className="mt-7 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {STEPS.map((step, index) => (
                <li key={step.title} className="relative border-l border-violet-400/20 pl-4">
                  <span className="absolute -left-[9px] top-1 grid h-4 w-4 place-items-center rounded-full bg-violet-500/20 text-[10px] font-semibold text-violet-200 ring-1 ring-violet-400/40">
                    {index + 1}
                  </span>
                  <h3 className="text-sm font-semibold text-white">{step.title}</h3>
                  <p className="mt-1.5 text-sm leading-relaxed text-slate-400">{step.body}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-5 py-10 lg:px-8">
          <div className="grid gap-4 lg:grid-cols-3">
            <div className="panel p-6 lg:col-span-2">
              <div className="flex items-start gap-3">
                <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl border border-mint-400/25 bg-mint-500/10">
                  <Lock className="h-5 w-5 text-mint-400" />
                </div>
                <div>
                  <h2 className="text-lg font-semibold">Private by construction</h2>
                  <p className="mt-1.5 text-sm leading-relaxed text-slate-400">
                    One owner account, created with a server-side setup token. The password is hashed with Argon2id
                    and the session lives in an HTTP-only cookie with double-submit CSRF protection and an origin
                    check. Your PRN and seat number are encrypted at rest and only ever displayed masked.
                  </p>
                </div>
              </div>
              <ul className="mt-5 grid gap-2 sm:grid-cols-2">
                {[
                  'CAPTCHA, OTP and rate limits are respected — never bypassed',
                  'No OTP is stored after verification',
                  'Data deletion and session revocation are built in',
                  'Three device classes share one backend and database',
                ].map((line) => (
                  <li key={line} className="flex items-start gap-2 text-sm text-slate-300">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-mint-400" />
                    {line}
                  </li>
                ))}
              </ul>
            </div>

            <div className="panel flex flex-col justify-between p-6">
              <div>
                <GraduationCap className="h-5 w-5 text-violet-300" />
                <h2 className="mt-3 text-lg font-semibold">One honest limit</h2>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-400">
                  Until the university declares the result for your PRN, there is nothing to retrieve. The app
                  records that state with evidence and keeps watching — it never invents a result.
                </p>
              </div>
              <p className="mt-4 text-xs leading-relaxed text-slate-500">
                An unrecognised portal response is stored as <span className="font-mono">UNKNOWN_PORTAL_STATE</span>,
                not guessed.
              </p>
            </div>
          </div>
        </section>

        <section id="get-the-app" className="mx-auto max-w-6xl scroll-mt-20 px-5 py-14 lg:px-8">
          <p className="label">Get started</p>
          <h2 className="mt-2 text-2xl font-semibold sm:text-3xl">Two ways in</h2>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-slate-400">
            Sign in on the web, or install the app on your phone. Both talk to the same backend, database and
            monitoring engine, so a state change reaches every device.
          </p>

          <div className="mt-7 grid gap-4 lg:grid-cols-2">
            <div className="panel flex flex-col p-6">
              <div className="flex items-center gap-3">
                <div className="grid h-10 w-10 place-items-center rounded-xl border border-violet-400/25 bg-violet-500/10">
                  <ShieldCheck className="h-5 w-5 text-violet-300" />
                </div>
                <div>
                  <h3 className="text-base font-semibold">Open the dashboard</h3>
                  <p className="text-xs text-slate-500">Web · signed in with your access password</p>
                </div>
              </div>
              <p className="mt-4 flex-1 text-sm leading-relaxed text-slate-400">
                Live portal state, the full check history, notifications, the retrieved result and its official
                document, plus system diagnostics — all in one place.
              </p>
              <Link to={status?.authenticated ? '/dashboard' : '/login'} className="btn-primary mt-5 w-full py-3">
                {status?.authenticated ? 'Open dashboard' : 'Sign in'}
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>

            <div className="panel flex flex-col p-6">
              <div className="flex items-center gap-3">
                <div className="grid h-10 w-10 place-items-center rounded-xl border border-mint-400/25 bg-mint-500/10">
                  <Smartphone className="h-5 w-5 text-mint-400" />
                </div>
                <div>
                  <h3 className="text-base font-semibold">Install on your phone</h3>
                  <p className="text-xs text-slate-500">
                    {platform === 'android' ? 'Android' : platform === 'ios' ? 'iPhone / iPad' : 'Phone, tablet or desktop'}
                    {' · '}
                    {installState === 'installed' ? 'already installed' : 'standalone app + push'}
                  </p>
                </div>
              </div>

              <div className="mt-4 flex-1 space-y-3 text-sm leading-relaxed text-slate-400">
                {installState === 'installed' ? (
                  <p className="flex items-start gap-2 text-mint-300">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
                    This app is already running installed. Notifications can be enabled from the dashboard.
                  </p>
                ) : platform === 'ios' ? (
                  <ol className="space-y-1.5">
                    <li>1. Open this page in Safari.</li>
                    <li>2. Tap the Share button.</li>
                    <li>3. Choose “Add to Home Screen”, then Add.</li>
                    <li className="text-slate-500">Push notifications need iOS 16.4+ and the installed app.</li>
                  </ol>
                ) : platform === 'android' ? (
                  <ol className="space-y-1.5">
                    <li>1. Open this page in Chrome.</li>
                    <li>2. Tap the menu (⋮) → “Install app”.</li>
                    <li>3. Confirm — it appears in your app drawer.</li>
                    <li className="text-slate-500">Allow notifications when the app asks, so alerts reach you.</li>
                  </ol>
                ) : (
                  <ol className="space-y-1.5">
                    <li>1. In Chrome or Edge, use the install icon in the address bar.</li>
                    <li>2. Confirm “Install”. It opens in its own window.</li>
                    <li className="text-slate-500">Safari on macOS: File → Add to Dock.</li>
                  </ol>
                )}

                {apk ? (
                  <div className="rounded-xl border border-white/10 bg-white/[0.03] p-3">
                    <p className="text-xs text-slate-400">
                      Direct Android build available · {(apk.size_bytes / (1024 * 1024)).toFixed(1)} MB
                    </p>
                    <a href={apk.download_url} className="btn-ghost mt-2 w-full justify-center py-2 text-sm" download>
                      <Download className="h-4 w-4" />
                      Download APK
                    </a>
                    <p className="mt-2 break-all font-mono text-[10px] text-slate-500">sha256 {apk.sha256}</p>
                  </div>
                ) : (
                  <p className="text-xs leading-relaxed text-slate-500">
                    No signed APK is published on this deployment, so the app installs straight from the browser —
                    no store account required, and it updates itself when the web app is updated.
                  </p>
                )}
              </div>

              {installState !== 'installed' && (
                <button
                  type="button"
                  onClick={handleInstall}
                  disabled={installState !== 'ready'}
                  className={`mt-5 w-full py-3 ${installState === 'ready' ? 'btn-primary' : 'btn-ghost opacity-70'}`}
                >
                  <Download className="h-4 w-4" />
                  {installState === 'ready' ? 'Install app' : 'Use the steps above'}
                </button>
              )}
              {installNote && <p className="mt-2 text-xs text-slate-500">{installNote}</p>}
            </div>
          </div>

          <div className="panel-tight mt-4 flex flex-wrap items-center justify-between gap-3 px-5 py-4">
            <p className="flex items-center gap-2 text-sm text-slate-400">
              <MonitorSmartphone className="h-4 w-4 text-violet-300" />
              Desktop dashboard, Android app and iPhone app share one encrypted backend.
            </p>
            <span className="flex items-center gap-1.5 text-xs text-slate-500">
              <Sparkles className="h-3.5 w-3.5" />
              Service v{health.data?.version ?? '1.0.0'}
            </span>
          </div>
        </section>
      </main>

      <footer className="relative z-10 border-t border-white/[0.06]">
        <div className="mx-auto flex max-w-6xl flex-col gap-3 px-5 py-6 text-xs text-slate-500 sm:flex-row sm:items-center sm:justify-between lg:px-8">
          <p>SIU Result Monitor · private deployment, one owner account.</p>
          <p>
            Not affiliated with Symbiosis International University. Monitors the public result portal without
            bypassing its CAPTCHA, OTP or rate limits.
          </p>
        </div>
      </footer>
    </div>
  )
}
