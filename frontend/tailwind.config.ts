import type { Config } from 'tailwindcss'

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: {
          950: '#050616',
          900: '#07081A',
          850: '#0A0B1E',
          800: '#0E1026',
          750: '#141731',
          700: '#1A1E3C',
          600: '#252A4D',
          500: '#353B66',
        },
        violet: {
          50: '#F3EEFF',
          100: '#E7DDFF',
          200: '#CBB4FF',
          300: '#AE8BFF',
          400: '#9061FF',
          500: '#7C3AED',
          600: '#6D28D9',
          700: '#5B21B6',
          800: '#4C1D95',
          900: '#3B1580',
        },
        mint: { 400: '#34E5B5', 500: '#10C99B', 600: '#0AA382' },
        amber: { 400: '#FFB84D', 500: '#F59E0B' },
        rose: { 400: '#FF7A90', 500: '#F43F5E' },
        sky: { 400: '#5BC8FF', 500: '#0EA5E9' },
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', '-apple-system', 'Segoe UI', 'sans-serif'],
        display: ['Sora', 'Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      borderRadius: {
        '4xl': '2rem',
        '5xl': '2.75rem',
      },
      boxShadow: {
        panel: '0 30px 80px -40px rgba(0,0,0,0.9), inset 0 1px 0 rgba(255,255,255,0.05)',
        glow: '0 0 0 1px rgba(124,58,237,0.35), 0 18px 60px -25px rgba(124,58,237,0.65)',
        lift: '0 24px 60px -30px rgba(0,0,0,0.85)',
      },
      backgroundImage: {
        'aurora':
          'radial-gradient(1200px 600px at 12% -10%, rgba(124,58,237,0.28), transparent 60%), radial-gradient(900px 500px at 88% 0%, rgba(14,165,233,0.16), transparent 55%), radial-gradient(700px 500px at 50% 110%, rgba(16,201,155,0.12), transparent 60%)',
        'violet-sheen': 'linear-gradient(135deg, #9061FF 0%, #7C3AED 45%, #5B21B6 100%)',
      },
      keyframes: {
        'fade-up': {
          '0%': { opacity: '0', transform: 'translateY(10px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        shimmer: {
          '0%': { backgroundPosition: '-200% 0' },
          '100%': { backgroundPosition: '200% 0' },
        },
        breathe: {
          '0%,100%': { opacity: '0.5', transform: 'scale(1)' },
          '50%': { opacity: '0.9', transform: 'scale(1.06)' },
        },
      },
      animation: {
        'fade-up': 'fade-up 0.5s ease both',
        shimmer: 'shimmer 2.4s linear infinite',
        breathe: 'breathe 6s ease-in-out infinite',
      },
    },
  },
  plugins: [],
} satisfies Config
