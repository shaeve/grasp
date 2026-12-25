/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        bg: '#0f1117',
        surface: '#1a1d27',
        accent: '#6c63ff',
        arcade: '#8b7bff',
        xp: '#6c63ff',
        mastery: '#4ade80',
        textp: '#e8e8f0',
        texts: '#8b8fa8',
        pass: '#4ade80',
        warn: '#fbbf24',
        fail: '#f87171'
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'monospace'],
        display: ['"Space Grotesk"', 'Inter', 'system-ui', 'sans-serif'],
        pixel: ['"Press Start 2P"', 'ui-monospace', 'monospace']
      }
    }
  },
  plugins: []
}
