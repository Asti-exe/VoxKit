import { useState } from 'react'
import { api, useStore } from '../lib'
import { VU, Btn } from './ui'

export default function Auth() {
  const setUser = useStore((s) => s.setUser)
  const [mode, setMode] = useState('login')
  const [email, setEmail] = useState('')
  const [pw, setPw] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit() {
    setErr(''); setBusy(true)
    try {
      const fn = mode === 'login' ? api.login : api.register
      const { access_token } = await fn(email, pw)
      localStorage.setItem('voxkit_token', access_token)
      setUser(await api.me())
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  return (
    <div className="min-h-screen grid lg:grid-cols-2">
      <div className="hidden lg:flex flex-col justify-between p-12 border-r border-line">
        <div className="font-mono text-sm text-dim tracking-widest">VOXKIT / OSS</div>
        <div>
          <VU className="h-16 mb-8" bars={22} />
          <h1 className="font-display text-5xl font-bold leading-[1.05]">
            Reshape<br />your <span className="text-signal2">voice</span>.<br />Own the whole stack.
          </h1>
          <p className="text-dim mt-5 max-w-sm">
            Real-time conversion, uploads, cloning and TTS — running entirely on your
            own machine. No paid APIs. No cloud bill.
          </p>
        </div>
        <div className="cable" />
      </div>

      <div className="flex items-center justify-center p-8">
        <div className="panel w-full max-w-sm p-7">
          <div className="flex gap-2 mb-6 font-mono text-sm">
            {['login', 'register'].map((m) => (
              <button key={m} onClick={() => setMode(m)}
                className={`px-3 py-1.5 rounded-lg ${mode === m ? 'bg-signal text-white' : 'text-dim'}`}>
                {m === 'login' ? 'Sign in' : 'Create account'}
              </button>
            ))}
          </div>
          <label className="block text-xs font-mono text-dim mb-1">EMAIL</label>
          <input value={email} onChange={(e) => setEmail(e.target.value)}
            className="chip w-full px-3 py-2 rounded-lg mb-4 text-sm" placeholder="you@studio.dev" />
          <label className="block text-xs font-mono text-dim mb-1">PASSWORD</label>
          <input type="password" value={pw} onChange={(e) => setPw(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && submit()}
            className="chip w-full px-3 py-2 rounded-lg mb-5 text-sm" placeholder="••••••••" />
          {err && <p className="text-hot text-xs mb-3 font-mono">{err}</p>}
          <Btn onClick={submit} disabled={busy || !email || !pw} className="w-full">
            {busy ? 'Working…' : mode === 'login' ? 'Sign in' : 'Create account'}
          </Btn>
          <p className="text-[11px] text-dim mt-4 text-center font-mono">
            Google / GitHub login wire up via Supabase free tier — see docs.
          </p>
        </div>
      </div>
    </div>
  )
}
