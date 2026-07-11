import { useState } from 'react'
import { AudioWaveform } from 'lucide-react'
import { api, useStore } from '../lib'
import { Btn, useToast } from './ui'

/* static scope-grid hero — honest: no audio yet, so nothing animates */
function ScopeGrid() {
  return (
    <svg viewBox="0 0 400 160" className="w-full max-w-md" aria-hidden>
      {[1, 2, 3].map((i) => (
        <line key={`h${i}`} x1="0" y1={i * 40} x2="400" y2={i * 40}
          stroke="rgb(var(--line))" strokeWidth="1" />
      ))}
      {[1, 2, 3, 4, 5, 6, 7].map((i) => (
        <line key={`v${i}`} x1={i * 50} y1="0" x2={i * 50} y2="160"
          stroke="rgb(var(--line))" strokeWidth="1" />
      ))}
      <path d="M0,80 C30,80 35,30 60,30 S95,120 120,120 145,50 170,50 205,95 230,95 255,20 280,20 315,130 340,130 375,80 400,80"
        fill="none" stroke="rgb(var(--vu))" strokeWidth="2" />
    </svg>
  )
}

export default function Auth() {
  const setUser = useStore((s) => s.setUser)
  const toast = useToast()
  const [mode, setMode] = useState('login')
  const [email, setEmail] = useState('')
  const [pw, setPw] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit() {
    setBusy(true)
    try {
      const fn = mode === 'login' ? api.login : api.register
      const { access_token } = await fn(email, pw)
      localStorage.setItem('voxkit_token', access_token)
      setUser(await api.me())
      toast.success(mode === 'login' ? 'Welcome back.' : 'Account created — welcome to voxkit.')
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  return (
    <div className="min-h-screen grid lg:grid-cols-2">
      <div className="hidden lg:flex flex-col justify-between p-12 border-r border-line">
        <div className="label">VOXKIT / OPEN SOURCE</div>
        <div>
          <ScopeGrid />
          <h1 className="font-display text-5xl font-semibold leading-[1.05] mt-8">
            Your voice,<br />re-<span className="text-vu">amplified</span>.
          </h1>
          <p className="text-dim mt-5 max-w-sm leading-relaxed">
            Real-time conversion, uploads, cloning and natural TTS — running
            entirely on your own machine. No paid APIs. No cloud bill.
          </p>
        </div>
        <div className="seam" />
      </div>

      <div className="flex items-center justify-center p-6 sm:p-8">
        <div className="panel w-full max-w-sm p-7">
          <div className="flex items-center gap-2.5 mb-6 lg:hidden">
            <AudioWaveform size={20} className="text-vu" aria-hidden />
            <span className="font-display font-semibold text-lg">voxkit</span>
          </div>
          <div className="flex gap-1 mb-6 font-mono text-sm" role="tablist" aria-label="Sign in or create account">
            {['login', 'register'].map((m) => (
              <button key={m} role="tab" aria-selected={mode === m} onClick={() => setMode(m)}
                className={`px-3 py-1.5 border-b-2 transition-colors duration-fast ${
                  mode === m ? 'border-vu text-bone' : 'border-transparent text-dim hover:text-bone'}`}>
                {m === 'login' ? 'Sign in' : 'Create account'}
              </button>
            ))}
          </div>
          <label htmlFor="auth-email" className="label block mb-1">EMAIL</label>
          <input id="auth-email" type="email" autoComplete="email" value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="chip w-full px-3 py-2 rounded-lg mb-4 text-sm" placeholder="you@studio.dev" />
          <label htmlFor="auth-pw" className="label block mb-1">PASSWORD</label>
          <input id="auth-pw" type="password" autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            value={pw} onChange={(e) => setPw(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && submit()}
            className="chip w-full px-3 py-2 rounded-lg mb-5 text-sm" placeholder="••••••••" />
          <Btn onClick={submit} disabled={busy || !email || !pw} busy={busy} className="w-full">
            {busy ? 'Working' : mode === 'login' ? 'Sign in' : 'Create account'}
          </Btn>
          <p className="text-[11px] text-dim mt-4 text-center font-mono">
            Google / GitHub login wires up via Supabase free tier — see docs.
          </p>
        </div>
      </div>
    </div>
  )
}
