export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
        display: ['"Space Grotesk"', 'system-ui', 'sans-serif'],
      },
      colors: {
        ink: '#0a0b0f', panel: '#12141c', line: '#242838',
        signal: '#7c5cff', signal2: '#22d3ee', hot: '#ff5c8a', dim: '#8a90a6',
      },
    },
  },
  plugins: [],
}
