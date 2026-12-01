import type { Config } from 'tailwindcss'

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: {
          950: '#05020C',
          900: '#0A0518',
          850: '#0E0722',
          800: '#140A2E',
          750: '#1B0F3D',
          700: '#241451',
          600: '#33196E',
          500: '#452392',
        },
        violet: {
          50: '#F5F0FF',
          100: '#EBE1FF',
          200: '#D5C2FF',
          300: '#BC9DFF',
          400: '#A78BFA',
          500: '#8B5CF6',
          600: '#7C3AED',
          700: '#6626C4',
          800: '#4C1D95',
          900: '#3B1580',
        },
        bloom: {
          100: '#FFEAF4',
          200: '#FFD1E8',
          300: '#FFA9D2',
          400: '#FF7AB6',
          500: '#F0509F',
          600: '#C9347F',
          700: '#9B2063',
        },
        ice: { 300: '#A6F1FF', 400: '#66E4FF', 500: '#22C7E8' },
        mint: { 200: '#A9F7DE', 300: '#6FEACB', 400: '#34E5B5', 500: '#10C99B', 600: '#0AA382' },
        amber: { 200: '#FFE3B0', 300: '#FFCB7A', 400: '#FFB84D', 500: '#F59E0B' },
        rose: { 300: '#FFA3B4', 400: '#FF7A90', 500: '#F43F5E' },
        sky: { 200: '#BFE8FF', 300: '#8AD6FF', 400: '#5BC8FF', 500: '#0EA5E9' },
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', '-apple-system', 'Segoe UI', 'sans-serif'],
        display: ['Sora', 'Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      borderRadius: {
        '4xl': '2rem',
        '5xl': '2.75rem',
        '6xl': '3.5rem',
      },
      boxShadow: {
        panel: '0 40px 120px -60px rgba(0,0,0,0.95), inset 0 1px 0 rgba(255,255,255,0.07)',
        glow: '0 0 0 1px rgba(240,80,159,0.35), 0 20px 70px -28px rgba(240,80,159,0.7)',
        lift: '0 30px 80px -40px rgba(0,0,0,0.9)',
        depth: '0 50px 90px -50px rgba(240,80,159,0.55), 0 24px 60px -30px rgba(10,5,24,0.9)',
        bloom: '0 0 60px -10px rgba(255,122,182,0.55)',
        rim: 'inset 0 1px 0 rgba(255,255,255,0.18), inset 0 -1px 0 rgba(0,0,0,0.35)',
      },
      backgroundImage: {
        aurora:
          'radial-gradient(1100px 700px at 10% -10%, rgba(240,80,159,0.34), transparent 62%), radial-gradient(900px 600px at 92% -6%, rgba(102,228,255,0.18), transparent 58%), radial-gradient(1000px 760px at 48% 108%, rgba(139,92,246,0.32), transparent 64%)',
        'bloom-sheen': 'linear-gradient(135deg, #FFA9D2 0%, #F0509F 38%, #8B5CF6 78%, #5B21B6 100%)',
        'violet-sheen': 'linear-gradient(135deg, #FF7AB6 0%, #A855F7 52%, #6D28D9 100%)',
        'glass-sheen': 'linear-gradient(160deg, rgba(255,255,255,0.10) 0%, rgba(255,255,255,0.02) 42%, rgba(255,255,255,0) 100%)',
        'edge-bloom': 'linear-gradient(140deg, rgba(255,122,182,0.55), rgba(139,92,246,0.28) 45%, rgba(255,255,255,0.04) 78%)',
      },
      keyframes: {
        'fade-up': {
          '0%': { opacity: '0', transform: 'translateY(12px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        shimmer: {
          '0%': { backgroundPosition: '-200% 0' },
          '100%': { backgroundPosition: '200% 0' },
        },
        breathe: {
          '0%,100%': { opacity: '0.45', transform: 'scale(1)' },
          '50%': { opacity: '0.85', transform: 'scale(1.07)' },
        },
        'float-3d': {
          '0%,100%': { transform: 'translate3d(0,0,0) rotateX(0deg) rotateY(0deg)' },
          '50%': { transform: 'translate3d(0,-14px,26px) rotateX(5deg) rotateY(-6deg)' },
        },
        orbit: {
          '0%': { transform: 'rotate(0deg)' },
          '100%': { transform: 'rotate(360deg)' },
        },
        drift: {
          '0%,100%': { transform: 'translate3d(-3%,0,0) scale(1)' },
          '50%': { transform: 'translate3d(3%,-2%,0) scale(1.06)' },
        },
      },
      animation: {
        'fade-up': 'fade-up 0.55s cubic-bezier(0.16,1,0.3,1) both',
        shimmer: 'shimmer 2.8s linear infinite',
        breathe: 'breathe 7s ease-in-out infinite',
        'float-3d': 'float-3d 11s ease-in-out infinite',
        orbit: 'orbit 26s linear infinite',
        drift: 'drift 18s ease-in-out infinite',
      },
    },
  },
  plugins: [],
} satisfies Config
