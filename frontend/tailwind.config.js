// voxkit design tokens — "console" system.
// Colors are CSS variables (see index.css) so the light theme swaps at the
// :root level without touching component classes.
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        display: ['"Archivo Variable"', 'Archivo', 'system-ui', 'sans-serif'],
        mono: ['"IBM Plex Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      colors: {
        ink: 'rgb(var(--ink) / <alpha-value>)',       // chassis
        panel: 'rgb(var(--panel) / <alpha-value>)',   // module face
        line: 'rgb(var(--line) / <alpha-value>)',     // panel seams
        bone: 'rgb(var(--bone) / <alpha-value>)',     // silkscreen text
        dim: 'rgb(var(--dim) / <alpha-value>)',       // secondary labels
        vu: 'rgb(var(--vu) / <alpha-value>)',         // VU amber — primary accent
        led: 'rgb(var(--led) / <alpha-value>)',       // signal green — live/success
        clip: 'rgb(var(--clip) / <alpha-value>)',     // clip red — errors only
      },
      borderRadius: { panel: '14px' },
      transitionDuration: { fast: '150ms' },
    },
  },
  plugins: [],
}
