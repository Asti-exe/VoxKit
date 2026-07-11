import { createContext, useContext, useEffect, useRef, useState, useCallback } from 'react'
import {
  User, UserRound, Globe, Laugh, Sparkles, Gamepad2, Bot, BookOpen,
  VenetianMask, Fingerprint, Mic, AudioLines, Play, Pause, Volume2,
  Loader2, CheckCircle2, AlertTriangle, X, Inbox,
} from 'lucide-react'

/* ------------------------------------------------------------------ */
/* tokens helpers                                                      */
/* ------------------------------------------------------------------ */
export const cssVar = (name) => `rgb(${getComputedStyle(document.documentElement).getPropertyValue(name).trim()})`
export const reducedMotion = () =>
  window.matchMedia('(prefers-reduced-motion: reduce)').matches

/* ------------------------------------------------------------------ */
/* buttons                                                             */
/* ------------------------------------------------------------------ */
export function Btn({ children, className = '', variant = 'solid', busy = false, ...p }) {
  const base = 'inline-flex items-center justify-center gap-2 font-mono text-sm px-4 py-2 rounded-lg ' +
    'transition-all duration-fast active:translate-y-px disabled:opacity-40 disabled:cursor-not-allowed disabled:active:translate-y-0'
  const styles = {
    solid: 'bg-vu text-ink font-medium hover:brightness-105',
    ghost: 'chip text-dim hover:text-bone hover:border-dim',
    danger: 'chip text-clip hover:bg-clip/10 hover:border-clip/50',
  }
  return (
    <button className={`${base} ${styles[variant]} ${className}`} {...p}>
      {busy && <Loader2 size={14} className="animate-spin" aria-hidden />}
      {children}
    </button>
  )
}

/* ------------------------------------------------------------------ */
/* voice cards — category iconography                                  */
/* ------------------------------------------------------------------ */
const CATEGORY_ICON = {
  male: User, female: UserRound, accent: Globe, cartoon: Laugh, anime: Sparkles,
  gaming: Gamepad2, robot: Bot, narrator: BookOpen, character: VenetianMask,
  custom: Fingerprint, natural: Mic,
}
export function CategoryIcon({ category, size = 13, className = '' }) {
  const I = CATEGORY_ICON[category] || AudioLines
  return <I size={size} className={className} aria-hidden />
}

export function VoiceCard({ v, selected, onClick, trailing = null }) {
  return (
    <div
      role="button" tabIndex={0} onClick={onClick}
      onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), onClick())}
      aria-pressed={selected} aria-label={`Voice: ${v.name}`}
      className={`w-full text-left p-3 rounded-xl border cursor-pointer transition-colors duration-fast ${
        selected ? 'border-vu bg-vu/10' : 'border-line hover:border-dim'
      }`}
    >
      <div className="flex items-center gap-2">
        <CategoryIcon category={v.category} className={selected ? 'text-vu' : 'text-dim'} />
        <span className="font-display font-medium text-sm flex-1 truncate">{v.name}</span>
        {trailing}
      </div>
      <p className="text-xs text-dim mt-1 leading-snug">{v.description}</p>
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* THE SCOPE — dual-trace oscilloscope on REAL audio (AnalyserNodes)   */
/* ------------------------------------------------------------------ */
export function Scope({ traces = [], live = false, height = 140, className = '' }) {
  // traces: [{ analyser: AnalyserNode|null, color: 'vu'|'bone'|'led', label }]
  const canvasRef = useRef(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    const dpr = window.devicePixelRatio || 1
    let raf, alive = true
    const still = reducedMotion()

    const colors = () => ({
      grid: cssVar('--line'), dim: cssVar('--dim'),
      vu: cssVar('--vu'), bone: cssVar('--bone'), led: cssVar('--led'),
    })

    function drawFrame() {
      if (!alive) return
      const w = canvas.clientWidth, h = canvas.clientHeight
      if (canvas.width !== w * dpr) { canvas.width = w * dpr; canvas.height = h * dpr }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      const c = colors()
      ctx.clearRect(0, 0, w, h)

      // graticule
      ctx.strokeStyle = c.grid; ctx.lineWidth = 1; ctx.globalAlpha = 0.6
      ctx.beginPath()
      for (let i = 1; i < 4; i++) { ctx.moveTo(0, (h / 4) * i); ctx.lineTo(w, (h / 4) * i) }
      for (let i = 1; i < 8; i++) { ctx.moveTo((w / 8) * i, 0); ctx.lineTo((w / 8) * i, h) }
      ctx.stroke()
      ctx.globalAlpha = 1

      let drew = false
      for (const t of traces) {
        if (!t.analyser) continue
        const n = t.analyser.fftSize
        const buf = new Float32Array(n)
        t.analyser.getFloatTimeDomainData(buf)
        ctx.strokeStyle = c[t.color] || c.vu
        ctx.lineWidth = 1.5
        ctx.beginPath()
        for (let i = 0; i < n; i++) {
          const x = (i / (n - 1)) * w
          const y = h / 2 - buf[i] * (h / 2) * 0.92
          i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)
        }
        ctx.stroke()
        drew = true
      }
      if (!drew) {          // flat center line when no signal
        ctx.strokeStyle = c.dim; ctx.globalAlpha = 0.5
        ctx.beginPath(); ctx.moveTo(0, h / 2); ctx.lineTo(w, h / 2); ctx.stroke()
        ctx.globalAlpha = 1
      }
      if (live && !still) raf = requestAnimationFrame(drawFrame)
    }

    drawFrame()
    // reduced motion: draw one frame per second instead of 60
    let slow
    if (live && still) slow = setInterval(drawFrame, 1000)
    return () => { alive = false; cancelAnimationFrame(raf); clearInterval(slow) }
  }, [traces, live])

  return (
    <div className={`relative rounded-xl border border-line bg-ink/60 overflow-hidden ${className}`}>
      <canvas ref={canvasRef} className="w-full block" style={{ height }} aria-hidden />
      {traces.some((t) => t.label) && (
        <div className="absolute top-2 right-2 flex gap-3">
          {traces.filter((t) => t.label).map((t) => (
            <span key={t.label} className="label flex items-center gap-1.5" style={{ letterSpacing: '0.12em' }}>
              <span className={`inline-block w-2 h-0.5 ${t.color === 'vu' ? 'bg-vu' : t.color === 'led' ? 'bg-led' : 'bg-bone'}`} />
              {t.label}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* ClipPlayer — DAW-style clip waveform + playhead + A/B compare       */
/* ------------------------------------------------------------------ */
async function decodePeaks(url, buckets = 480) {
  const res = await fetch(url)
  if (!res.ok) throw new Error('could not load audio')
  const arr = await res.arrayBuffer()
  const actx = new (window.AudioContext || window.webkitAudioContext)()
  const audio = await actx.decodeAudioData(arr)
  const data = audio.getChannelData(0)
  const per = Math.max(1, Math.floor(data.length / buckets))
  const peaks = new Float32Array(buckets)
  for (let b = 0; b < buckets; b++) {
    let m = 0
    const off = b * per
    for (let i = off; i < Math.min(off + per, data.length); i++) {
      const a = Math.abs(data[i]); if (a > m) m = a
    }
    peaks[b] = m
  }
  actx.close()
  return { peaks, duration: audio.duration, blobUrl: url }
}

export function ClipPlayer({ sources, className = '' }) {
  // sources: [{ label, url }] — 1 = simple player, 2 = A/B compare
  const [sel, setSel] = useState(0)
  const [clips, setClips] = useState({})       // idx -> {peaks,duration} | 'loading' | 'error'
  const [playing, setPlaying] = useState(false)
  const [pos, setPos] = useState(0)
  const audioRef = useRef(null)
  const canvasRef = useRef(null)
  const rafRef = useRef()

  const cur = clips[sel]
  useEffect(() => { setSel(0); setClips({}); setPlaying(false); setPos(0) }, [sources])
  useEffect(() => {
    let dead = false
    if (!sources[sel] || clips[sel]) return
    setClips((c) => ({ ...c, [sel]: 'loading' }))
    decodePeaks(sources[sel].url)
      .then((d) => !dead && setClips((c) => ({ ...c, [sel]: d })))
      .catch(() => !dead && setClips((c) => ({ ...c, [sel]: 'error' })))
    return () => { dead = true }
  }, [sel, sources])   // eslint-disable-line

  // draw waveform + playhead
  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    const dpr = window.devicePixelRatio || 1
    const w = canvas.clientWidth, h = canvas.clientHeight
    if (canvas.width !== w * dpr) { canvas.width = w * dpr; canvas.height = h * dpr }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    ctx.clearRect(0, 0, w, h)
    if (!cur || cur === 'loading' || cur === 'error') return
    const { peaks, duration } = cur
    const mid = h / 2
    const bw = w / peaks.length
    const playX = duration ? (pos / duration) * w : 0
    for (let i = 0; i < peaks.length; i++) {
      const x = i * bw
      const ph = Math.max(1, peaks[i] * (h * 0.86))
      ctx.fillStyle = x <= playX ? cssVar('--vu') : cssVar('--dim')
      ctx.globalAlpha = x <= playX ? 1 : 0.55
      ctx.fillRect(x, mid - ph / 2, Math.max(1, bw - 1), ph)
    }
    ctx.globalAlpha = 1
    if (playing || pos > 0) {
      ctx.fillStyle = cssVar('--bone')
      ctx.fillRect(playX - 0.5, 0, 1, h)
    }
  }, [cur, pos, playing])

  const tick = useCallback(() => {
    const a = audioRef.current
    if (!a) return
    setPos(a.currentTime)
    if (!a.paused && !a.ended) rafRef.current = requestAnimationFrame(tick)
  }, [])

  function toggle() {
    const a = audioRef.current
    if (!a) return
    if (a.paused) { a.play(); setPlaying(true); rafRef.current = requestAnimationFrame(tick) }
    else { a.pause(); setPlaying(false); cancelAnimationFrame(rafRef.current) }
  }
  function seek(e) {
    const a = audioRef.current
    if (!a || !cur || cur === 'loading' || cur === 'error') return
    const r = e.currentTarget.getBoundingClientRect()
    a.currentTime = ((e.clientX - r.left) / r.width) * (cur.duration || 0)
    setPos(a.currentTime)
  }
  function switchTo(i) {
    const a = audioRef.current
    const t = a ? a.currentTime : 0
    setSel(i); setPlaying(false); cancelAnimationFrame(rafRef.current)
    // keep position for true A/B (both clips share a timeline after conversion)
    requestAnimationFrame(() => {
      const na = audioRef.current
      if (na) { na.currentTime = Math.min(t, na.duration || t); setPos(na.currentTime) }
    })
  }

  const fmt = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`

  return (
    <div className={`chip rounded-xl p-3 ${className}`}>
      {sources.length > 1 && (
        <div className="flex gap-1 mb-2" role="tablist" aria-label="Compare original and converted">
          {sources.map((s, i) => (
            <button key={s.label} role="tab" aria-selected={sel === i} onClick={() => switchTo(i)}
              className={`font-mono text-[11px] px-2.5 py-1 rounded-md transition-colors duration-fast ${
                sel === i ? 'bg-vu text-ink font-medium' : 'text-dim hover:text-bone'}`}>
              {s.label}
            </button>
          ))}
        </div>
      )}
      <div className="flex items-center gap-3">
        <button onClick={toggle} aria-label={playing ? 'Pause' : 'Play'}
          disabled={!cur || cur === 'loading' || cur === 'error'}
          className="w-9 h-9 shrink-0 rounded-full bg-vu text-ink flex items-center justify-center
                     transition-transform duration-fast active:scale-95 disabled:opacity-40">
          {playing ? <Pause size={16} /> : <Play size={16} className="ml-0.5" />}
        </button>
        <div className="flex-1 min-w-0">
          {cur === 'loading' && <div className="skeleton h-12 w-full" />}
          {cur === 'error' && <p className="text-clip text-xs font-mono">could not load waveform</p>}
          <canvas ref={canvasRef} onClick={seek}
            className={`w-full h-12 block cursor-pointer ${cur && cur !== 'loading' && cur !== 'error' ? '' : 'hidden'}`}
            aria-label="Waveform — click to seek" role="slider"
            aria-valuemin={0} aria-valuemax={cur?.duration || 0} aria-valuenow={pos} />
        </div>
        <span className="font-mono text-[11px] text-dim shrink-0 tabular-nums">
          {fmt(pos)} / {cur?.duration ? fmt(cur.duration) : '–:––'}
        </span>
      </div>
      <audio ref={audioRef} src={sources[sel]?.url} onEnded={() => { setPlaying(false); setPos(0) }}
        preload="auto" className="hidden" />
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* toasts                                                              */
/* ------------------------------------------------------------------ */
const ToastCtx = createContext(null)
export const useToast = () => useContext(ToastCtx)

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const push = useCallback((kind, msg) => {
    const id = Date.now() + Math.random()
    setToasts((t) => [...t, { id, kind, msg }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4200)
  }, [])
  const api = {
    success: (m) => push('success', m),
    error: (m) => push('error', m),
  }
  return (
    <ToastCtx.Provider value={api}>
      {children}
      <div aria-live="polite" className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-w-[calc(100vw-2rem)] sm:max-w-sm">
        {toasts.map((t) => (
          <div key={t.id}
            className={`toast-in panel px-4 py-3 flex items-start gap-2.5 shadow-lg border-l-2 ${
              t.kind === 'success' ? 'border-l-led' : 'border-l-clip'}`}>
            {t.kind === 'success'
              ? <CheckCircle2 size={16} className="text-led shrink-0 mt-0.5" aria-hidden />
              : <AlertTriangle size={16} className="text-clip shrink-0 mt-0.5" aria-hidden />}
            <p className="text-sm leading-snug flex-1">{t.msg}</p>
            <button onClick={() => setToasts((x) => x.filter((y) => y.id !== t.id))}
              aria-label="Dismiss notification" className="text-dim hover:text-bone">
              <X size={14} />
            </button>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}

/* ------------------------------------------------------------------ */
/* skeleton + empty state                                              */
/* ------------------------------------------------------------------ */
export function Skeleton({ className = '' }) {
  return <div className={`skeleton ${className}`} aria-hidden />
}

export function EmptyState({ icon: I = Inbox, title, hint, action = null }) {
  return (
    <div className="flex flex-col items-center text-center py-10 px-4">
      <div className="w-12 h-12 rounded-full border border-line flex items-center justify-center mb-4">
        <I size={20} className="text-dim" aria-hidden />
      </div>
      <p className="font-display font-medium">{title}</p>
      {hint && <p className="text-sm text-dim mt-1 max-w-xs">{hint}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

/* small level LED strip (compact status, not the fake VU bars) */
export function LevelLED({ level = 0, label, className = '' }) {
  const n = 12
  const lit = Math.min(n, Math.round(level * 3 * n))
  return (
    <div className={`flex items-center gap-2 ${className}`} aria-label={`${label} level`}>
      {label && <span className="label w-8" style={{ letterSpacing: '0.12em' }}>{label}</span>}
      <div className="flex gap-[3px]">
        {Array.from({ length: n }).map((_, i) => (
          <span key={i} className={`w-1.5 h-3 rounded-[2px] ${
            i < lit ? (i >= n - 2 ? 'bg-clip' : i >= n - 5 ? 'bg-vu' : 'bg-led') : 'bg-line'
          }`} />
        ))}
      </div>
    </div>
  )
}

export { Volume2, Loader2 }
