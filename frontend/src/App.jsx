import { useEffect, useState } from 'react'
import { api, useStore } from './lib'
import { VU } from './components/ui'
import Auth from './components/Auth'
import Studio from './components/Studio'
import Realtime from './components/Realtime'
import Dashboard from './components/Dashboard'

const TABS = [['studio', 'Studio'], ['realtime', 'Real-time'], ['dashboard', 'Dashboard']]

export default function App() {
  const { user, setUser, logout } = useStore()
  const [tab, setTab] = useState('studio')
  const [refreshKey, setRefreshKey] = useState(0)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    if (localStorage.getItem('voxkit_token'))
      api.me().then(setUser).catch(() => localStorage.removeItem('voxkit_token')).finally(() => setReady(true))
    else setReady(true)
  }, [])

  if (!ready) return null
  if (!user) return <Auth />

  return (
    <div className="min-h-screen">
      <header className="border-b border-line sticky top-0 backdrop-blur bg-ink/70 z-10">
        <div className="max-w-6xl mx-auto px-5 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <VU bars={5} className="h-6" />
            <span className="font-display font-bold text-lg tracking-tight">voxkit</span>
            <span className="font-mono text-[10px] text-dim border border-line rounded px-1.5 py-0.5">OSS</span>
          </div>
          <nav className="flex items-center gap-1 font-mono text-sm">
            {TABS.map(([k, l]) => (
              <button key={k} onClick={() => setTab(k)}
                className={`px-3 py-1.5 rounded-lg ${tab === k ? 'bg-signal text-white' : 'text-dim hover:text-white'}`}>{l}</button>
            ))}
            <button onClick={logout} className="ml-2 px-3 py-1.5 rounded-lg text-dim hover:text-hot">exit</button>
          </nav>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-5 py-8">
        {tab === 'studio' && <Studio onDone={() => setRefreshKey((k) => k + 1)} />}
        {tab === 'realtime' && <Realtime />}
        {tab === 'dashboard' && <Dashboard refreshKey={refreshKey} />}
      </main>

      <footer className="max-w-6xl mx-auto px-5 pb-10">
        <div className="cable mb-4" />
        <p className="font-mono text-[11px] text-dim">
          {user.email} · plan: {user.plan} · self-hosted · zero API cost
        </p>
      </footer>
    </div>
  )
}
