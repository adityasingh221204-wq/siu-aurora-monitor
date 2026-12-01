import { useEffect, useState } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { usePrefersReducedMotion } from '@/hooks/usePrefersReducedMotion'

export interface OrbitItem {
  icon: LucideIcon
  title: string
  body: string
  tone: 'bloom' | 'violet' | 'ice'
}

const TONES: Record<OrbitItem['tone'], { art: string; ring: string; icon: string }> = {
  bloom: {
    art: 'radial-gradient(120% 90% at 20% 0%, rgba(255,169,210,0.85), transparent 60%), radial-gradient(90% 80% at 90% 100%, rgba(240,80,159,0.65), transparent 62%), linear-gradient(160deg, #2A1040, #160A2C)',
    ring: 'ring-bloom-400/40',
    icon: 'text-bloom-200',
  },
  violet: {
    art: 'radial-gradient(110% 90% at 80% 0%, rgba(167,139,250,0.8), transparent 60%), radial-gradient(90% 80% at 10% 100%, rgba(91,33,182,0.75), transparent 62%), linear-gradient(160deg, #1B0F3D, #120827)',
    ring: 'ring-violet-400/40',
    icon: 'text-violet-200',
  },
  ice: {
    art: 'radial-gradient(110% 90% at 30% 0%, rgba(102,228,255,0.55), transparent 58%), radial-gradient(90% 80% at 90% 90%, rgba(139,92,246,0.6), transparent 62%), linear-gradient(160deg, #0E1638, #0A0518)',
    ring: 'ring-ice-400/35',
    icon: 'text-ice-300',
  },
}

/**
 * A curved, orbital card rail. Cards sit on an ellipse in 3D: the active card
 * faces the viewer while its neighbours recede in Z and rotate away, exactly the
 * "carousel on a curve" arrangement of the reference artwork.
 */
export default function OrbitRail({ items, intervalMs = 5200 }: { items: OrbitItem[]; intervalMs?: number }) {
  const [active, setActive] = useState(0)
  const [paused, setPaused] = useState(false)
  const reduced = usePrefersReducedMotion()
  const count = items.length

  useEffect(() => {
    if (reduced || paused || count < 2) return
    const id = window.setInterval(() => setActive((current) => (current + 1) % count), intervalMs)
    return () => window.clearInterval(id)
  }, [count, intervalMs, paused, reduced])

  const offsetOf = (index: number) => {
    let delta = index - active
    if (delta > count / 2) delta -= count
    if (delta < -count / 2) delta += count
    return delta
  }

  const step = (direction: -1 | 1) => setActive((current) => (current + direction + count) % count)

  return (
    <div
      className="relative"
      onPointerEnter={() => setPaused(true)}
      onPointerLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
    >
      <div className="pointer-events-none absolute inset-x-0 top-10 mx-auto h-[320px] w-[min(760px,92%)]">
        <div className="arc-ring inset-x-0 top-6 h-[300px] opacity-70" />
        <div className="arc-ring inset-x-12 top-16 h-[240px] opacity-40" />
      </div>

      <div className="scene relative h-[430px] sm:h-[450px]">
        <div className="preserve-3d absolute inset-0">
          {items.map((item, index) => {
            const delta = offsetOf(index)
            const distance = Math.abs(delta)
            const tone = TONES[item.tone]
            const hidden = distance > 2
            return (
              <button
                key={item.title}
                type="button"
                onClick={() => setActive(index)}
                aria-label={`${item.title} — ${index + 1} of ${count}`}
                aria-current={index === active}
                tabIndex={index === active ? 0 : -1}
                className={`absolute left-1/2 top-1/2 w-[268px] -translate-x-1/2 -translate-y-1/2 text-left transition-[transform,opacity] duration-700 ease-[cubic-bezier(0.16,1,0.3,1)] ${
                  hidden ? 'pointer-events-none' : ''
                }`}
                style={{
                  transform: `translate(-50%, -50%) translateX(${(delta * 216).toFixed(1)}px) translateZ(${(
                    -distance * 150
                  ).toFixed(1)}px) rotateY(${(-delta * 26).toFixed(2)}deg) scale(${(1 - distance * 0.045).toFixed(3)})`,
                  opacity: hidden ? 0 : Math.max(0.2, 1 - distance * 0.3),
                  zIndex: 20 - distance,
                }}
              >
                <div
                  className={`relative overflow-hidden rounded-[30px] border border-white/[0.12] p-5 shadow-depth ring-1 ${tone.ring} ${
                    index === active ? 'bg-white/[0.07]' : 'bg-white/[0.03]'
                  } backdrop-blur-2xl`}
                  style={{ backgroundImage: tone.art }}
                >
                  <div className="pointer-events-none absolute inset-0 bg-glass-sheen" />
                  <div className="relative flex h-[188px] flex-col justify-between">
                    <span className="grid h-11 w-11 place-items-center rounded-2xl border border-white/20 bg-black/25 backdrop-blur">
                      <item.icon className={`h-5 w-5 ${tone.icon}`} />
                    </span>
                    <div>
                      <p className="font-display text-[15px] font-semibold leading-snug text-white">{item.title}</p>
                      <p className="mt-1.5 line-clamp-3 text-xs leading-relaxed text-white/70">{item.body}</p>
                    </div>
                  </div>
                  {index === active && (
                    <span className="pointer-events-none absolute inset-x-6 bottom-0 h-px glow-line" />
                  )}
                </div>
                {/* soft floor reflection */}
                <div
                  aria-hidden="true"
                  className="mx-auto mt-1 h-10 w-[86%] rounded-[50%] opacity-50 blur-xl"
                  style={{ background: 'radial-gradient(closest-side, rgba(255,122,182,0.45), transparent)' }}
                />
              </button>
            )
          })}
        </div>
      </div>

      <div className="relative z-30 mt-1 flex items-center justify-center gap-3">
        <button
          type="button"
          onClick={() => step(-1)}
          aria-label="Previous stage"
          className="grid h-9 w-9 place-items-center rounded-full border border-white/[0.12] bg-white/[0.05] text-white/80 backdrop-blur-xl transition hover:border-bloom-300/50 hover:text-white"
        >
          <ChevronLeft className="h-4 w-4" />
        </button>
        <div className="flex items-center gap-1.5" role="tablist" aria-label="Monitoring stages">
          {items.map((item, index) => (
            <button
              key={item.title}
              type="button"
              role="tab"
              aria-selected={index === active}
              aria-label={item.title}
              onClick={() => setActive(index)}
              className={`h-1.5 rounded-full transition-all duration-300 ${
                index === active ? 'w-7 bg-bloom-sheen' : 'w-1.5 bg-white/25 hover:bg-white/50'
              }`}
            />
          ))}
        </div>
        <button
          type="button"
          onClick={() => step(1)}
          aria-label="Next stage"
          className="grid h-9 w-9 place-items-center rounded-full border border-white/[0.12] bg-white/[0.05] text-white/80 backdrop-blur-xl transition hover:border-bloom-300/50 hover:text-white"
        >
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>
    </div>
  )
}
