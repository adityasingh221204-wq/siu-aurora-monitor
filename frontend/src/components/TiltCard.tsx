import { useRef, useState } from 'react'
import type { PointerEvent, ReactNode } from 'react'
import { usePrefersReducedMotion } from '@/hooks/usePrefersReducedMotion'

interface TiltState {
  rx: number
  ry: number
  gx: number
  gy: number
  active: boolean
}

const IDLE: TiltState = { rx: 0, ry: 0, gx: 50, gy: 30, active: false }

/**
 * Wraps content in a card that tilts in real 3D space under the pointer and
 * carries a specular highlight that tracks the cursor. Transform values stay in
 * state so the whole movement is one composited CSS transform.
 */
export default function TiltCard({
  children,
  className = '',
  intensity = 9,
  lift = 18,
}: {
  children: ReactNode
  className?: string
  intensity?: number
  lift?: number
}) {
  const ref = useRef<HTMLDivElement>(null)
  const [state, setState] = useState<TiltState>(IDLE)
  const reduced = usePrefersReducedMotion()

  const handleMove = (event: PointerEvent<HTMLDivElement>) => {
    if (reduced || !ref.current) return
    const rect = ref.current.getBoundingClientRect()
    const px = (event.clientX - rect.left) / rect.width
    const py = (event.clientY - rect.top) / rect.height
    setState({
      rx: (0.5 - py) * intensity * 2,
      ry: (px - 0.5) * intensity * 2,
      gx: px * 100,
      gy: py * 100,
      active: true,
    })
  }

  return (
    <div className="scene-near" style={{ transformStyle: 'preserve-3d' }}>
      <div
        ref={ref}
        onPointerMove={handleMove}
        onPointerLeave={() => setState(IDLE)}
        className={`relative preserve-3d transition-transform duration-300 ease-out will-change-transform ${className}`}
        style={{
          transform: `rotateX(${state.rx.toFixed(2)}deg) rotateY(${state.ry.toFixed(2)}deg) translateZ(${
            state.active ? lift : 0
          }px)`,
        }}
      >
        {children}
        <span
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 rounded-[inherit] opacity-0 transition-opacity duration-300"
          style={{
            opacity: state.active ? 1 : 0,
            background: `radial-gradient(420px circle at ${state.gx}% ${state.gy}%, rgba(255,255,255,0.16), transparent 62%)`,
          }}
        />
      </div>
    </div>
  )
}
