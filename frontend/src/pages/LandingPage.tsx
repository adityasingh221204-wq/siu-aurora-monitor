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
import OrbitRail from '@/components/OrbitRail'
import type { OrbitItem } from '@/components/OrbitRail'
import StarField from '@/components/StarField'
import TiltCard from '@/components/TiltCard'
import { api } from '@/lib/api'
import { useAuth } from '@/hooks/useAuth'
import { useInstallPrompt } from '@/hooks/useInstallPrompt'

const FEATURES: { icon: LucideIcon; title: string; body: string; accent: string }[] = [
  {
    icon: Timer,
    title: 'Checks every 5 minutes',
    body: 'A server-side worker probes the official SIU result portal on a fixed interval — 288 checks a day — with no laptop, phone or tab left open.',
    accent: 'text-bloom-300',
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
    accent: 'text-amber-300',
  },
  {
    icon: FileCheck2,
    title: 'Documents kept immediately',
    body: 'The portal deletes its result file about a minute after it is viewed. Any official page or PDF is persisted to private storage the moment it is fetched.',
    accent: 'text-ice-300',
  },
  {
    icon: Lock,
    title: 'Your PRN stays encrypted',
    body: 'PRN and seat number are encrypted at rest with Fernet, shown only masked in the UI, and never placed in a URL, a log line or a push payload.',
    accent: 'text-violet-300',
  },
  {
    icon: History,
    title: 'Full audit trail',
    body: 'Every check, state transition and account event is recorded with its evidence, so a quiet day and a broken day never look the same.',
    accent: 'text-bloom-200',
  },
]

const STAGES: OrbitItem[] = [
  {
    icon: Timer,
    title: 'The worker asks the portal',
    body: 'Each interval submits your PRN to the official result endpoint and stores the exact response body it received.',
    tone: 'bloom',
  },
  {
    icon: Activity,
    title: 'The response is classified',
    body: 'Signatures are matched against the portal’s real markup. An unfamiliar body becomes UNKNOWN_PORTAL_STATE — never read as “not declared”.',
    tone: 'violet',
  },
  {
    icon: BellRing,
    title: 'You are told, once',
    body: 'Only a genuine transition produces a notification, deduplicated per state so repeat checks stay quiet.',
    tone: 'ice',
  },
  {
    icon: GraduationCap,
    title: 'The real result is retrieved',
    body: 'When a declared result appears, the app walks the portal’s own workflow — seat number, feedback, OTP — and saves the official document.',
    tone: 'bloom',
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
  const cta = status?.authenticated ? '/dashboard' : '/login'

  return (
    <div className="relative min-h-screen overflow-hidden">
      {/* Ambient layers */}
      <div className="pointer-events-none fixed inset-0 -z-10">
        <div className="absolute inset-0 bg-aurora" />
        <div className="absolute inset-0 opacity-80">
          <StarField density={120} />
        </div>
        <div className="absolute inset-0 grain" />
        <div className="arc-ring left-1/2 top-[52%] h-[900px] w-[900px] -translate-x-1/2 opacity-25" />
        <div className="arc-ring left-1/2 top-[64%] h-[1240px] w-[1240px] -translate-x-1/2 opacity-15" />
      </div>

      {/* Nav */}
      <header className="sticky top-0 z-40 px-4 pt-4 lg:px-6">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 rounded-full border border-white/10 bg-ink-900/55 px-3 py-2.5 shadow-panel backdrop-blur-2xl">
          <Link to="/" className="flex items-center gap-2.5 pl-1">
            <span className="relative grid h-9 w-9 place-items-center rounded-2xl bg-bloom-sheen shadow-glow">
              <span className="absolute inset-[1px] rounded-[13px] bg-[radial-gradient(120%_90%_at_30%_10%,rgba(255,255,255,0.55),transparent_58%)]" />
              <Sparkles className="relative h-4 w-4 text-white" />
            </span>
            <span className="leading-tight">
              <span className="block font-display text-[13px] font-semibold tracking-tight text-white">SIU Aurora</span>
              <span className="block text-[9px] uppercase tracking-[0.24em] text-bloom-200/60">Result monitor</span>
            </span>
          </Link>

          <nav className="hidden items-center gap-1 text-[13px] text-slate-300 md:flex">
            {[
              { href: '#how-it-works', label: 'How it works' },
              { href: '#features', label: 'Features' },
              { href: '#privacy', label: 'Privacy' },
              { href: '#get-the-app', label: 'Get the app' },
            ].map((link) => (
              <a
                key={link.href}
                href={link.href}
                className="rounded-full px-3.5 py-1.5 transition-colors hover:bg-white/[0.07] hover:text-white"
              >
                {link.label}
              </a>
            ))}
          </nav>

          <Link
            to={cta}
            className="group flex items-center gap-2 rounded-full border border-white/[0.15] bg-white/[0.06] py-1.5 pl-4 pr-1.5 text-[13px] font-semibold text-white backdrop-blur-xl transition hover:border-bloom-300/50 hover:bg-white/[0.1]"
          >
            {status?.authenticated ? 'Dashboard' : 'Sign in'}
            <span className="grid h-7 w-7 place-items-center rounded-full bg-bloom-sheen transition-transform group-hover:translate-x-0.5">
              <ArrowRight className="h-3.5 w-3.5 text-white" />
            </span>
          </Link>
        </div>
      </header>

      <main className="relative z-10">
        {/* Hero */}
        <section className="mx-auto grid max-w-6xl items-center gap-10 px-5 pb-6 pt-10 lg:grid-cols-[1.06fr_1fr] lg:px-8 lg:pt-16">
          <motion.div
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, ease: [0.16, 1, 0.3, 1] }}
          >
            <span className="chip border-white/[0.12] bg-white/[0.06] text-slate-200">
              <span className="relative flex h-1.5 w-1.5">
                <span
                  className={`absolute inline-flex h-full w-full rounded-full ${
                    online ? 'animate-ping bg-mint-400 opacity-70' : 'bg-slate-500'
                  }`}
                />
                <span className={`relative inline-flex h-1.5 w-1.5 rounded-full ${online ? 'bg-mint-400' : 'bg-slate-500'}`} />
              </span>
              {online ? 'Monitoring service online' : health.isLoading ? 'Contacting service…' : 'Service unreachable'}
            </span>

            <h1 className="mt-6 text-balance font-display text-[40px] font-semibold leading-[1.02] tracking-tight sm:text-6xl lg:text-[68px]">
              Know the moment your SIU result is <span className="text-bloom">declared.</span>
            </h1>

            <p className="mt-6 max-w-xl text-[15px] leading-relaxed text-slate-300/90">
              A private monitor for the official Symbiosis International University result portal. It runs in the
              cloud, checks on a schedule, tells you when something genuinely changes, and keeps the official
              document the university releases.
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link to={cta} className="btn-primary px-6 py-3.5">
                <ShieldCheck className="h-4 w-4" />
                {status?.authenticated ? 'Open dashboard' : 'Sign in to monitor'}
                <ArrowRight className="h-4 w-4" />
              </Link>
              <a href="#get-the-app" className="btn-ghost px-6 py-3.5">
                <Smartphone className="h-4 w-4" />
                Get the app
              </a>
            </div>

            <dl className="mt-10 grid max-w-lg grid-cols-3 gap-3">
              {[
                { k: 'Interval', v: '5 min' },
                { k: 'Checks / day', v: '288' },
                { k: 'Accounts', v: '1' },
              ].map((item) => (
                <div key={item.k} className="panel-tight px-3.5 py-3">
                  <dt className="text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-400/80">{item.k}</dt>
                  <dd className="mt-1 font-display text-lg font-semibold text-white">{item.v}</dd>
                </div>
              ))}
            </dl>
          </motion.div>

          {/* 3D scene + live card */}
          <div className="relative h-[400px] sm:h-[460px] lg:h-[560px]">
            <Hero3D className="h-full w-full" />
            <motion.div
              initial={{ opacity: 0, y: 20, rotateX: 12 }}
              animate={{ opacity: 1, y: 0, rotateX: 0 }}
              transition={{ duration: 0.8, delay: 0.25, ease: [0.16, 1, 0.3, 1] }}
              className="scene absolute -bottom-2 left-0 w-[248px] sm:left-2"
            >
              <div className="preserve-3d animate-float-3d rounded-[26px] border border-white/[0.14] bg-ink-900/70 p-4 shadow-depth backdrop-blur-2xl">
                <div className="flex items-center justify-between">
                  <p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-bloom-200/70">Service</p>
                  <Cloud className="h-3.5 w-3.5 text-ice-300/80" />
                </div>
                <p className="mt-2 font-display text-xl font-semibold text-white">
                  {online ? 'Online' : health.isLoading ? 'Connecting' : 'Unreachable'}
                </p>
                <div className="mt-3 space-y-1.5 text-[11px] text-slate-400">
                  <p className="flex items-center justify-between gap-2">
                    <span>Version</span>
                    <span className="font-mono text-slate-300">{health.data?.version ?? '—'}</span>
                  </p>
                  <p className="flex items-center justify-between gap-2">
                    <span>Runs on</span>
                    <span className="text-slate-300">server</span>
                  </p>
                  <p className="flex items-center justify-between gap-2">
                    <span>Documents</span>
                    <span className="text-slate-300">encrypted</span>
                  </p>
                </div>
                <div className="mt-3 h-px w-full glow-line" />
                <p className="mt-2.5 text-[10px] leading-relaxed text-slate-500">
                  Live from <span className="font-mono">/api/health</span>
                </p>
              </div>
            </motion.div>
          </div>
        </section>

        {/* Orbital rail */}
        <section id="how-it-works" className="relative mx-auto max-w-6xl scroll-mt-24 px-5 py-16 lg:px-8">
          <div className="mx-auto max-w-2xl text-center">
            <p className="text-[11px] font-semibold uppercase tracking-[0.24em] text-bloom-200/70">The monitoring loop</p>
            <h2 className="mt-3 font-display text-3xl font-semibold sm:text-[42px]">
              Four stages, every <span className="text-bloom">interval</span>
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-slate-400">
              Each stage is a real, recorded step in the backend — not an animation. Drag or tap a card to walk the
              loop.
            </p>
          </div>
          <div className="mt-10">
            <OrbitRail items={STAGES} />
          </div>
        </section>

        {/* Features */}
        <section id="features" className="mx-auto max-w-6xl scroll-mt-24 px-5 py-10 lg:px-8">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.24em] text-bloom-200/70">What it does</p>
              <h2 className="mt-3 max-w-2xl font-display text-3xl font-semibold sm:text-[40px]">
                Built around the portal’s real behaviour, not a mock-up of it.
              </h2>
            </div>
            <span className="chip border-white/[0.12] bg-white/[0.05] text-slate-300">
              <Sparkles className="h-3 w-3 text-bloom-300" />
              Real backend, no simulation
            </span>
          </div>

          <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((feature, index) => (
              <motion.div
                key={feature.title}
                initial={{ opacity: 0, y: 14 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true, margin: '-40px' }}
                transition={{ duration: 0.45, delay: index * 0.04 }}
              >
                <TiltCard intensity={7} lift={14} className="h-full rounded-[30px]">
                  <article className="relative h-full overflow-hidden rounded-[30px] border border-white/10 bg-white/[0.045] p-6 shadow-panel backdrop-blur-2xl">
                    <div className="pointer-events-none absolute -right-12 -top-16 h-40 w-40 rounded-full bg-bloom-500/20 blur-3xl" />
                    <div className="preserve-3d">
                      <span className="layer-1 grid h-11 w-11 place-items-center rounded-2xl border border-white/[0.14] bg-white/[0.06]">
                        <feature.icon className={`h-5 w-5 ${feature.accent}`} />
                      </span>
                      <h3 className="layer-2 mt-5 font-display text-[17px] font-semibold text-white">{feature.title}</h3>
                      <p className="mt-2 text-sm leading-relaxed text-slate-400">{feature.body}</p>
                    </div>
                    <span className="pointer-events-none absolute inset-x-6 bottom-0 h-px glow-line opacity-60" />
                  </article>
                </TiltCard>
              </motion.div>
            ))}
          </div>
        </section>

        {/* Privacy */}
        <section id="privacy" className="mx-auto max-w-6xl scroll-mt-24 px-5 py-10 lg:px-8">
          <div className="grid gap-5 lg:grid-cols-3">
            <div className="panel p-7 lg:col-span-2">
              <div className="flex items-start gap-4">
                <div className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl border border-mint-400/25 bg-mint-500/10">
                  <Lock className="h-5 w-5 text-mint-300" />
                </div>
                <div>
                  <h2 className="font-display text-xl font-semibold">Private by construction</h2>
                  <p className="mt-2 text-sm leading-relaxed text-slate-400">
                    One owner account, created with a server-side setup token. The password is hashed with Argon2id
                    and the session lives in an HTTP-only cookie with double-submit CSRF protection and an origin
                    check. Your PRN and seat number are encrypted at rest and only ever displayed masked.
                  </p>
                </div>
              </div>
              <ul className="mt-6 grid gap-2.5 sm:grid-cols-2">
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

            <div className="panel flex flex-col justify-between p-7">
              <div>
                <GraduationCap className="h-5 w-5 text-bloom-300" />
                <h2 className="mt-3 font-display text-xl font-semibold">One honest limit</h2>
                <p className="mt-2 text-sm leading-relaxed text-slate-400">
                  Until the university declares the result for your PRN, there is nothing to retrieve. The app
                  records that state with evidence and keeps watching — it never invents a result.
                </p>
              </div>
              <p className="mt-5 text-xs leading-relaxed text-slate-500">
                An unrecognised portal response is stored as <span className="font-mono">UNKNOWN_PORTAL_STATE</span>,
                not guessed.
              </p>
            </div>
          </div>
        </section>

        {/* Get the app */}
        <section id="get-the-app" className="mx-auto max-w-6xl scroll-mt-24 px-5 py-16 lg:px-8">
          <div className="mx-auto max-w-2xl text-center">
            <p className="text-[11px] font-semibold uppercase tracking-[0.24em] text-bloom-200/70">Get started</p>
            <h2 className="mt-3 font-display text-3xl font-semibold sm:text-[42px]">
              Two ways <span className="text-bloom">in</span>
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-slate-400">
              Sign in on the web, or install the app on your phone. Both talk to the same backend, database and
              monitoring engine, so a state change reaches every device.
            </p>
          </div>

          <div className="mt-10 grid gap-5 lg:grid-cols-2">
            <div className="panel flex flex-col p-7">
              <div className="flex items-center gap-3.5">
                <div className="grid h-11 w-11 place-items-center rounded-2xl border border-bloom-400/30 bg-bloom-500/12">
                  <ShieldCheck className="h-5 w-5 text-bloom-200" />
                </div>
                <div>
                  <h3 className="font-display text-base font-semibold">Open the dashboard</h3>
                  <p className="text-xs text-slate-500">Web · signed in with your access password</p>
                </div>
              </div>
              <p className="mt-4 flex-1 text-sm leading-relaxed text-slate-400">
                Live portal state, the full check history, notifications, the retrieved result and its official
                document, plus system diagnostics — all in one place.
              </p>
              <Link to={cta} className="btn-primary mt-6 w-full py-3.5">
                {status?.authenticated ? 'Open dashboard' : 'Sign in'}
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>

            <div className="panel flex flex-col p-7">
              <div className="flex items-center gap-3.5">
                <div className="grid h-11 w-11 place-items-center rounded-2xl border border-ice-400/25 bg-ice-500/10">
                  <Smartphone className="h-5 w-5 text-ice-300" />
                </div>
                <div>
                  <h3 className="font-display text-base font-semibold">Install on your phone</h3>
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
                  <div className="rounded-2xl border border-white/10 bg-white/[0.04] p-3.5">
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
                  className={`mt-6 w-full py-3.5 ${installState === 'ready' ? 'btn-primary' : 'btn-ghost opacity-70'}`}
                >
                  <Download className="h-4 w-4" />
                  {installState === 'ready' ? 'Install app' : 'Use the steps above'}
                </button>
              )}
              {installNote && <p className="mt-2 text-xs text-slate-500">{installNote}</p>}
            </div>
          </div>

          <div className="panel-tight mt-5 flex flex-wrap items-center justify-between gap-3 px-5 py-4">
            <p className="flex items-center gap-2 text-sm text-slate-400">
              <MonitorSmartphone className="h-4 w-4 text-bloom-200" />
              Desktop dashboard, Android app and iPhone app share one encrypted backend.
            </p>
            <span className="flex items-center gap-1.5 text-xs text-slate-500">
              <Sparkles className="h-3.5 w-3.5 text-bloom-300" />
              Service v{health.data?.version ?? '1.0.0'}
            </span>
          </div>
        </section>
      </main>

      <footer className="relative z-10 border-t border-white/[0.07]">
        <div className="mx-auto flex max-w-6xl flex-col gap-3 px-5 py-7 text-xs text-slate-500 sm:flex-row sm:items-center sm:justify-between lg:px-8">
          <p>SIU Aurora · private deployment, one owner account.</p>
          <p>
            Not affiliated with Symbiosis International University. Monitors the public result portal without
            bypassing its CAPTCHA, OTP or rate limits.
          </p>
        </div>
      </footer>
    </div>
  )
}
