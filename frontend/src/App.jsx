import { useEffect, useState } from 'react'
import { AudioWaveform, Sun, Moon, LogOut } from 'lucide-react'
import { api, useStore } from './lib'
import { ToastProvider } from './components/ui'
import Auth from './components/Auth'
import Studio from './components/Studio'
import Realtime from './components/Realtime'
import Dashboard from './components/Dashboard'

const TABS = [['studio', 'Studio'], ['realtime', 'Real-time'], ['dashboard', 'Dashboard']]

function useTheme() {
  const [theme, setTheme] = useState(document.documentElement.dataset.theme === 'light' ? 'light' : 'dark')
  const toggle = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    setTheme(next)
    if (next === 'light') document.documentElement.dataset.theme = 'light'
    else delete document.documentElement.dataset.theme
    localStorage.setItem('voxkit_theme', next)
  }
  return [theme, toggle]
}

export default function App() {
  const { user, setUser, logout } = useStore()
  const [tab, setTab] = useState('studio')
  const [refreshKey, setRefreshKey] = useState(0)
  const [ready, setReady] = useState(false)
  const [theme, toggleTheme] = useTheme()

  useEffect(() => {
    if (localStorage.getItem('voxkit_token'))
      api.me().then(setUser).catch(() => localStorage.removeItem('voxkit_token')).finally(() => setReady(true))
    else setReady(true)
  }, [])

  if (!ready) return null

  return (
    <ToastProvider>
      {!user ? <Auth /> : (
        <div className="min-h-screen flex flex-col">
          <header className="border-b border-line sticky top-0 backdrop-blur bg-ink/80 z-10">
            <div className="max-w-6xl mx-auto px-4 sm:px-5 h-14 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2.5 min-w-0">
                <AudioWaveform size={20} className="text-vu shrink-0" aria-hidden />
                <span className="font-display font-semibold text-lg tracking-tight">voxkit</span>
                <span className="label border border-line rounded px-1.5 py-0.5 hidden sm:inline">OSS</span>
              </div>
              <nav className="flex items-center gap-0.5 sm:gap-1 font-mono text-xs sm:text-sm" aria-label="Main">
                {TABS.map(([k, l]) => (
                  <button key={k} onClick={() => setTab(k)} aria-current={tab === k ? 'page' : undefined}
                    className={`px-2.5 sm:px-3 py-1.5 border-b-2 transition-colors duration-fast ${
                      tab === k ? 'border-vu text-bone' : 'border-transparent text-dim hover:text-bone'}`}>
                    {l}
                  </button>
                ))}
                <button onClick={toggleTheme} aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
                  className="ml-1 sm:ml-2 p-2 rounded-lg text-dim hover:text-bone transition-colors duration-fast">
                  {theme === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
                </button>
                <button onClick={logout} aria-label="Sign out"
                  className="p-2 rounded-lg text-dim hover:text-clip transition-colors duration-fast">
                  <LogOut size={15} />
                </button>
              </nav>
            </div>
          </header>

          <main className="max-w-6xl w-full mx-auto px-4 sm:px-5 py-6 sm:py-8 flex-1">
            <div key={tab} className="tabfade">
              {tab === 'studio' && <Studio onDone={() => setRefreshKey((k) => k + 1)} />}
              {tab === 'realtime' && <Realtime />}
              {tab === 'dashboard' && <Dashboard refreshKey={refreshKey} onGoStudio={() => setTab('studio')} />}
            </div>
          </main>

          <footer className="max-w-6xl w-full mx-auto px-4 sm:px-5 pb-8">
            <div className="seam mb-4" />
            <p className="font-mono text-[11px] text-dim">
              {user.email} · plan {user.plan} · self-hosted · zero API cost
            </p>
          </footer>
        </div>
      )}
    </ToastProvider>
  )
}
