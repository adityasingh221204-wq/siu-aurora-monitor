import { Suspense, useMemo, useRef } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import { Float, MeshDistortMaterial, Sparkles } from '@react-three/drei'
import type { Group, Mesh } from 'three'
import { usePrefersReducedMotion } from '@/hooks/usePrefersReducedMotion'

type Shard = { position: [number, number, number]; size: number; color: string }

const SHARDS: Shard[] = [
  { position: [1.72, 0.5, -0.3], size: 0.11, color: '#FFA9D2' },
  { position: [-1.62, -0.62, 0.28], size: 0.09, color: '#A78BFA' },
  { position: [0.42, 1.62, -0.5], size: 0.08, color: '#66E4FF' },
  { position: [-0.78, 1.28, 0.42], size: 0.07, color: '#FFD1E8' },
  { position: [1.18, -1.24, 0.18], size: 0.1, color: '#C084FC' },
  { position: [-1.28, 0.98, -0.62], size: 0.06, color: '#FF7AB6' },
]

function AuroraOrb() {
  const core = useRef<Mesh>(null)
  const shell = useRef<Mesh>(null)
  const shards = useRef<Group>(null)
  const pivot = useRef<Group>(null)

  useFrame((state, delta) => {
    if (core.current) core.current.rotation.y += delta * 0.22
    if (shell.current) {
      shell.current.rotation.y -= delta * 0.12
      shell.current.rotation.x += delta * 0.04
    }
    if (shards.current) shards.current.rotation.y += delta * 0.3
    if (pivot.current) {
      const { x, y } = state.pointer
      pivot.current.rotation.x += (y * 0.26 - pivot.current.rotation.x) * 0.05
      pivot.current.rotation.y += (x * 0.4 - pivot.current.rotation.y) * 0.05
    }
  })

  return (
    <group ref={pivot}>
      <Float speed={1.5} rotationIntensity={0.32} floatIntensity={0.9}>
        <mesh ref={core}>
          <icosahedronGeometry args={[1.02, 18]} />
          <MeshDistortMaterial
            color="#F0509F"
            emissive="#7C3AED"
            emissiveIntensity={0.62}
            roughness={0.18}
            metalness={0.62}
            distort={0.36}
            speed={1.5}
          />
        </mesh>

        <mesh ref={shell}>
          <icosahedronGeometry args={[1.36, 1]} />
          <meshBasicMaterial color="#FFC9E4" wireframe transparent opacity={0.14} />
        </mesh>

        <mesh rotation={[Math.PI / 2.25, 0.22, 0.1]}>
          <torusGeometry args={[1.66, 0.006, 8, 140]} />
          <meshBasicMaterial color="#FF7AB6" transparent opacity={0.6} />
        </mesh>
        <mesh rotation={[Math.PI / 1.75, -0.42, 0.55]}>
          <torusGeometry args={[2.02, 0.004, 8, 160]} />
          <meshBasicMaterial color="#66E4FF" transparent opacity={0.28} />
        </mesh>
        <mesh rotation={[Math.PI / 2.6, 0.9, -0.3]}>
          <torusGeometry args={[1.9, 0.003, 8, 160]} />
          <meshBasicMaterial color="#C084FC" transparent opacity={0.3} />
        </mesh>

        <group ref={shards}>
          {SHARDS.map((shard) => (
            <mesh key={`${shard.position.join(',')}`} position={shard.position}>
              <octahedronGeometry args={[shard.size, 0]} />
              <meshStandardMaterial
                color={shard.color}
                emissive={shard.color}
                emissiveIntensity={1.4}
                roughness={0.2}
                metalness={0.4}
              />
            </mesh>
          ))}
        </group>

        <Sparkles count={42} scale={[4.4, 4.4, 4.4]} size={2.4} speed={0.35} color="#FFD1E8" opacity={0.8} />
      </Float>
    </group>
  )
}

function StaticOrb() {
  return (
    <div className="relative h-full w-full">
      <div className="absolute left-1/2 top-1/2 h-36 w-36 -translate-x-1/2 -translate-y-1/2 rounded-full bg-[radial-gradient(circle_at_32%_26%,#FFD1E8,#F0509F_46%,#6D28D9_100%)] blur-[0.5px] shadow-depth" />
      <div className="absolute left-1/2 top-1/2 h-[210px] w-[210px] -translate-x-1/2 -translate-y-1/2 rounded-full border border-bloom-300/40" />
      <div className="absolute left-1/2 top-1/2 h-[268px] w-[268px] -translate-x-1/2 -translate-y-1/2 rounded-full border border-violet-300/25" />
      <div className="absolute left-1/2 top-1/2 h-[320px] w-[320px] -translate-x-1/2 -translate-y-1/2 rounded-full border border-ice-400/15" />
    </div>
  )
}

export default function Hero3D({ className = '' }: { className?: string }) {
  const reduced = usePrefersReducedMotion()
  const staticScene = useMemo(() => (reduced ? <StaticOrb /> : null), [reduced])

  return (
    <div className={`relative ${className}`} aria-hidden="true">
      <div className="halo left-1/2 top-1/2 h-64 w-64 -translate-x-1/2 -translate-y-1/2 bg-bloom-500/35" />
      <div className="halo left-[62%] top-[30%] h-40 w-40 bg-violet-500/30" />
      {staticScene ?? (
        <Suspense fallback={<StaticOrb />}>
          <Canvas
            dpr={[1, 1.75]}
            camera={{ position: [0, 0, 4.5], fov: 45 }}
            gl={{ antialias: true, alpha: true }}
          >
            <ambientLight intensity={0.55} />
            <directionalLight position={[3, 4, 5]} intensity={2.2} color="#FFD1E8" />
            <directionalLight position={[-4, -2.2, 2]} intensity={1.4} color="#66E4FF" />
            <pointLight position={[0, 0, 3]} intensity={2.4} color="#F0509F" distance={9} />
            <AuroraOrb />
          </Canvas>
        </Suspense>
      )}
    </div>
  )
}
