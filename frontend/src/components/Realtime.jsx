import { useEffect, useRef, useState } from 'react'
import { api, token } from '../lib'
import { Btn } from './ui'

// Mic capture runs in an AudioWorklet (the deprecated ScriptProcessorNode is
// unreliable and can stall). It batches 128-sample render quanta into ~43ms
// chunks and posts them to the main thread, which sends PCM16 over the socket.
const WORKLET = `
class MicCapture extends AudioWorkletProcessor {
  constructor() { super(); this.bufs = []; this.len = 0; this.target = 2048 }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0]
    if (ch) {
      this.bufs.push(new Float32Array(ch)); this.len += ch.length
      if (this.len >= this.target) {
        const all = new Float32Array(this.len); let o = 0
        for (const b of this.bufs) { all.set(b, o); o += b.length }
        this.bufs = []; this.len = 0
        this.port.postMessage(all, [all.buffer])
      }
    }
    return true
  }
}
registerProcessor('mic-capture', MicCapture)
`

const STATUS_LABEL = {
  idle: 'Real-time changer', connecting: 'Connecting…',
  live: 'Live — speak now', reconnecting: 'Reconnecting…', error: 'Connection failed',
}

function Meter({ label, level }) {
  return (
    <div className="flex items-center gap-2">
      <span className="font-mono text-[10px] uppercase text-dim w-8">{label}</span>
      <div className="h-2 flex-1 rounded bg-line/40 overflow-hidden">
        <div className="h-full bg-signal transition-[width] duration-75"
          style={{ width: `${Math.min(100, level * 300)}%` }} />
      </div>
    </div>
  )
}

export default function Realtime() {
  const [voices, setVoices] = useState([])
  const [preset, setPreset] = useState('male_warm')
  const [status, setStatus] = useState('idle')
  const [err, setErr] = useState('')
  const [inLvl, setInLvl] = useState(0)
  const [outLvl, setOutLvl] = useState(0)
  const [health, setHealth] = useState({ underruns: 0, cushion: 150 })
  const ref = useRef({})
  const live = status === 'live' || status === 'reconnecting'

  useEffect(() => { api.voices().then((v) => setVoices(v.builtin)).catch(() => {}) }, [])
  useEffect(() => {
    if (status === 'live' && ref.current.ws?.readyState === 1)
      ref.current.ws.send(JSON.stringify({ preset }))
  }, [preset, status])
  // Meter/health UI updates are throttled to ~7fps: calling setState per
  // audio chunk (23x/s) janks the main thread, which delays ws.onmessage
  // and causes the very playback underruns we're trying to avoid.
  useEffect(() => {
    if (!live) return
    const id = setInterval(() => {
      setInLvl(ref.current.inLvl || 0)
      setOutLvl(ref.current.outLvl || 0)
      setHealth({ underruns: ref.current.underruns || 0,
                  cushion: Math.round((ref.current.cushion || 0.15) * 1000) })
    }, 150)
    return () => clearInterval(id)
  }, [live])
  useEffect(() => () => stop(), [])

  function rms(f32) {
    let s = 0
    for (let i = 0; i < f32.length; i++) s += f32[i] * f32[i]
    return Math.sqrt(s / f32.length)
  }

  function connect(ctx) {
    // Send the AudioContext's REAL rate: Chrome on Windows usually runs 48000
    // no matter what you request; the server runs its engine at this rate so
    // capture, conversion, and playback all agree (no chipmunk/slow audio).
    const proto = location.protocol === 'https:' ? 'wss' : 'ws'
    const base = import.meta.env.VITE_API?.replace(/^http/, 'ws') || `${proto}://${location.host}`
    const ws = new WebSocket(
      `${base}/ws/realtime?token=${token()}&preset=${preset}&sr=${Math.round(ctx.sampleRate)}`)
    ws.binaryType = 'arraybuffer'
    ref.current.ws = ws
    ref.current.playT = 0

    ws.onopen = () => { ref.current.retries = 0; setStatus('live'); setErr('') }
    ws.onmessage = (m) => {
      if (typeof m.data === 'string') return
      const pcm = new Int16Array(m.data)
      if (!pcm.length) return
      const buf = ctx.createBuffer(1, pcm.length, ctx.sampleRate)
      const ch = buf.getChannelData(0)
      for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 32768
      ref.current.outLvl = rms(ch)
      const s = ctx.createBufferSource(); s.buffer = buf; s.connect(ctx.destination)
      // Jitter-buffered playback: build a cushion ONCE, then schedule chunks
      // back-to-back so they play gap-free. Only rebuild after a true
      // underrun (clock nearly caught up with the schedule); re-adding lead
      // per-chunk (the old code) turned every jitter spike into an audible
      // gap + click. The cushion grows adaptively if underruns keep coming
      // (busy machine), trading a little latency for smoothness.
      const now = ctx.currentTime
      if (!ref.current.playT || ref.current.playT < now + 0.02) {
        if (ref.current.playT) {
          ref.current.underruns = (ref.current.underruns || 0) + 1
          ref.current.cushion = Math.min(0.35, (ref.current.cushion || 0.15) + 0.05)
        }
        ref.current.cushion = ref.current.cushion || 0.15
        ref.current.playT = now + ref.current.cushion
      }
      s.start(ref.current.playT); ref.current.playT += buf.duration
    }
    ws.onerror = () => setErr('WebSocket error — is the backend running on :8000?')
    ws.onclose = () => {
      if (!ref.current.wantLive) return
      const n = (ref.current.retries = (ref.current.retries || 0) + 1)
      if (n > 5) { setStatus('error'); setErr('Lost connection after 5 retries.'); return }
      setStatus('reconnecting')
      setTimeout(() => { if (ref.current.wantLive) connect(ctx) }, 400 * n)
    }
  }

  async function start() {
    setErr(''); setStatus('connecting')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
      })
      const ctx = new (window.AudioContext || window.webkitAudioContext)()
      await ctx.resume()
      const url = URL.createObjectURL(new Blob([WORKLET], { type: 'application/javascript' }))
      await ctx.audioWorklet.addModule(url)
      URL.revokeObjectURL(url)

      const src = ctx.createMediaStreamSource(stream)
      const node = new AudioWorkletNode(ctx, 'mic-capture')
      node.port.onmessage = (e) => {
        const f = e.data
        ref.current.inLvl = rms(f)
        const ws = ref.current.ws
        if (!ws || ws.readyState !== 1) return
        const pcm = new Int16Array(f.length)
        for (let i = 0; i < f.length; i++) pcm[i] = Math.max(-1, Math.min(1, f[i])) * 32767
        ws.send(pcm.buffer)
      }
      // keep the worklet pulled by the graph without echoing the raw mic
      const sink = ctx.createGain(); sink.gain.value = 0
      src.connect(node); node.connect(sink); sink.connect(ctx.destination)

      ref.current = { stream, ctx, node, sink, wantLive: true, retries: 0 }
      connect(ctx)
    } catch (e) { setStatus('error'); setErr(e.message) }
  }

  function stop() {
    const { stream, ctx, node, sink, ws } = ref.current
    ref.current.wantLive = false
    try { ws?.close(); node?.disconnect(); sink?.disconnect(); ctx?.close(); stream?.getTracks().forEach((t) => t.stop()) } catch {}
    ref.current = {}; setStatus('idle'); setInLvl(0); setOutLvl(0)
  }

  const dot = { idle: 'bg-line', connecting: 'bg-yellow-400 animate-pulse', live: 'bg-emerald-400',
                reconnecting: 'bg-yellow-400 animate-pulse', error: 'bg-hot' }[status]

  return (
    <div className="panel p-8 max-w-2xl">
      <div className="flex items-center gap-3 mb-4">
        <span className={`w-3 h-3 rounded-full ${dot}`} />
        <div>
          <p className="font-display text-lg">{STATUS_LABEL[status]}</p>
          <p className="text-xs text-dim">Mic → convert → headphones. Use headphones to avoid feedback.</p>
        </div>
      </div>

      <div className="space-y-2 mb-6">
        <Meter label="mic" level={inLvl} />
        <Meter label="out" level={outLvl} />
        {live && (
          <p className="font-mono text-[10px] text-dim">
            buffer {health.cushion}ms · underruns {health.underruns}
            {health.underruns > 5 ? ' — machine is struggling; close heavy apps' : ''}
          </p>
        )}
      </div>

      <div className="flex flex-wrap gap-2 mb-6">
        {voices.map((v) => (
          <button key={v.id} onClick={() => setPreset(v.id)}
            className={`font-mono text-xs px-3 py-1.5 rounded-lg border ${
              preset === v.id ? 'border-signal bg-signal/10 text-white' : 'border-line text-dim'}`}>
            {v.name}
          </button>
        ))}
      </div>

      {err && <p className="text-hot text-xs mb-4 font-mono">{err}</p>}
      {live || status === 'connecting'
        ? <Btn variant="danger" onClick={stop}>Stop</Btn>
        : <Btn onClick={start}>Start microphone</Btn>}
      <p className="text-[11px] text-dim mt-4 font-mono">
        CPU DSP path: subtle natural presets + character effects, ~50–150ms round trip.
        Honest note: fully-human voice swap in real time needs the optional GPU
        neural engine (Seed-VC/RVC) — see backend/app/engine/neural.py.
      </p>
    </div>
  )
}
