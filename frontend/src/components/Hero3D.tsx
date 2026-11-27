import { Suspense, useMemo, useRef } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import { Float, MeshDistortMaterial, Ring } from '@react-three/drei'
import type { Group, Mesh } from 'three'
import { usePrefersReducedMotion } from '@/hooks/usePrefersReducedMotion'

function Orb() {
  const mesh = useRef<Mesh>(null)
  const group = useRef<Group>(null)

  useFrame((state, delta) => {
    if (mesh.current) mesh.current.rotation.y += delta * 0.18
    if (group.current) {
      const { x, y } = state.pointer
      group.current.rotation.x += (y * 0.22 - group.current.rotation.x) * 0.06
      group.current.rotation.y += (x * 0.35 - group.current.rotation.y) * 0.06
    }
  })

  return (
    <group ref={group}>
      <Float speed={1.6} rotationIntensity={0.35} floatIntensity={0.8}>
        <mesh ref={mesh}>
          <icosahedronGeometry args={[1.05, 12]} />
          <MeshDistortMaterial
            color="#7C3AED"
            emissive="#4C1D95"
            emissiveIntensity={0.55}
            roughness={0.25}
            metalness={0.65}
            distort={0.32}
            speed={1.6}
          />
        </mesh>
        <Ring args={[1.42, 1.46, 64]} rotation={[Math.PI / 2.35, 0.2, 0]}>
          <meshBasicMaterial color="#9061FF" transparent opacity={0.35} side={2} />
        </Ring>
        <Ring args={[1.72, 1.735, 96]} rotation={[Math.PI / 1.8, -0.35, 0.4]}>
          <meshBasicMaterial color="#5BC8FF" transparent opacity={0.18} side={2} />
        </Ring>
      </Float>
    </group>
  )
}

function StaticOrb() {
  return (
    <div className="relative h-full w-full">
      <div className="absolute left-1/2 top-1/2 h-32 w-32 -translate-x-1/2 -translate-y-1/2 rounded-full bg-gradient-to-br from-violet-300 via-violet-500 to-violet-800 blur-[1px]" />
      <div className="absolute left-1/2 top-1/2 h-44 w-44 -translate-x-1/2 -translate-y-1/2 rounded-full border border-violet-400/30" />
      <div className="absolute left-1/2 top-1/2 h-56 w-56 -translate-x-1/2 -translate-y-1/2 rounded-full border border-sky-400/15" />
    </div>
  )
}

export default function Hero3D({ className = '' }: { className?: string }) {
  const reduced = usePrefersReducedMotion()
  const content = useMemo(() => (reduced ? <StaticOrb /> : null), [reduced])

  return (
    <div className={`relative ${className}`} aria-hidden="true">
      <div className="absolute inset-0 rounded-full bg-violet-600/20 blur-3xl" />
      {content ?? (
        <Suspense fallback={<StaticOrb />}>
          <Canvas dpr={[1, 1.6]} camera={{ position: [0, 0, 4.2], fov: 45 }} gl={{ antialias: true, alpha: true }}>
            <ambientLight intensity={0.7} />
            <directionalLight position={[3, 4, 5]} intensity={2.1} color="#CBB4FF" />
            <directionalLight position={[-4, -2, 2]} intensity={1.1} color="#5BC8FF" />
            <Orb />
          </Canvas>
        </Suspense>
      )}
    </div>
  )
}
