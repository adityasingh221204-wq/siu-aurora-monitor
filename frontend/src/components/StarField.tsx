import { useEffect, useRef } from 'react'
import { usePrefersReducedMotion } from '@/hooks/usePrefersReducedMotion'

interface Star {
  x: number
  y: number
  z: number
  r: number
  t: number
}

/**
 * A cheap parallax starfield drawn on a 2D canvas. Layers of depth (`z`) drive
 * size, brightness and drift speed, so the sky feels volumetric without a WebGL
 * context. It draws exactly one frame when the reader prefers reduced motion.
 */
export default function StarField({
  density = 110,
  className = '',
  tone = 'bloom',
}: {
  density?: number
  className?: string
  tone?: 'bloom' | 'ice' | 'violet'
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const reduced = usePrefersReducedMotion()

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    const palette = {
      bloom: [255, 190, 225],
      ice: [180, 240, 255],
      violet: [205, 180, 255],
    }[tone]

    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    let stars: Star[] = []
    let width = 0
    let height = 0
    let frame = 0

    const build = () => {
      const rect = canvas.getBoundingClientRect()
      width = rect.width
      height = rect.height
      canvas.width = Math.max(1, Math.round(width * dpr))
      canvas.height = Math.max(1, Math.round(height * dpr))
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      stars = Array.from({ length: density }, () => ({
        x: Math.random() * width,
        y: Math.random() * height,
        z: 0.25 + Math.random() * 0.75,
        r: 0.3 + Math.random() * 1.5,
        t: Math.random() * Math.PI * 2,
      }))
    }

    build()
    const observer = new ResizeObserver(build)
    observer.observe(canvas)

    const draw = () => {
      ctx.clearRect(0, 0, width, height)
      for (const star of stars) {
        star.t += reduced ? 0 : 0.012 * star.z
        star.y -= reduced ? 0 : 0.075 * star.z
        if (star.y < -6) {
          star.y = height + 6
          star.x = Math.random() * width
        }
        const twinkle = reduced ? 0.75 : 0.55 + Math.sin(star.t) * 0.35
        const alpha = (0.12 + twinkle * 0.65) * (0.4 + star.z * 0.6)
        ctx.beginPath()
        ctx.fillStyle = `rgba(${palette[0]}, ${palette[1]}, ${palette[2]}, ${alpha.toFixed(3)})`
        ctx.arc(star.x, star.y, star.r * star.z * 1.35, 0, Math.PI * 2)
        ctx.fill()
      }
      if (!reduced) frame = requestAnimationFrame(draw)
    }

    frame = requestAnimationFrame(draw)
    return () => {
      cancelAnimationFrame(frame)
      observer.disconnect()
    }
  }, [density, reduced, tone])

  return <canvas ref={canvasRef} aria-hidden="true" className={`pointer-events-none h-full w-full ${className}`} />
}
