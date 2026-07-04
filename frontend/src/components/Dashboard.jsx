import { useEffect, useState } from 'react'
import { api } from '../lib'
import { Btn, VU } from './ui'

function Stat({ label, value, sub }) {
  return (
    <div className="panel p-5">
      <p className="font-mono text-[10px] text-dim tracking-widest">{label}</p>
      <p className="font-display text-3xl font-semibold mt-2">{value}</p>
      {sub && <p className="text-xs text-dim mt-1">{sub}</p>}
    </div>
  )
}

export default function Dashboard({ refreshKey }) {
  const [dash, setDash] = useState(null)
  const [projects, setProjects] = useState([])

  const load = () => {
    api.dashboard().then(setDash).catch(() => {})
    api.projects().then(setProjects).catch(() => {})
  }
  useEffect(load, [refreshKey])

  async function del(id) {
    await api.delProject(id); load()
  }

  const u = dash?.usage
  const lim = dash?.limits
  const fmt = (n) => (n === -1 ? '∞' : n)

  return (
    <div className="space-y-6">
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Stat label="PLAN" value={(dash?.plan || '—').toUpperCase()}
          sub={lim && `${fmt(lim.conversions)} conversions / mo`} />
        <Stat label="CONVERSIONS" value={u ? u.conversions_this_month : '—'}
          sub={lim && `of ${fmt(lim.conversions)} this month`} />
        <Stat label="STORAGE" value={u ? `${u.storage_mb}MB` : '—'}
          sub={lim && `of ${fmt(lim.storage_mb)}MB`} />
        <Stat label="PROJECTS" value={u ? u.projects : '—'} sub="saved" />
      </div>

      <div className="panel p-6">
        <div className="flex items-center justify-between mb-4">
          <p className="font-mono text-xs text-dim tracking-widest">DOWNLOAD HISTORY</p>
          <VU bars={10} className="h-6" />
        </div>
        {projects.length === 0 && <p className="text-dim text-sm">No projects yet. Convert something in the Studio.</p>}
        <div className="divide-y divide-line">
          {projects.map((p) => (
            <div key={p.id} className="py-3 flex items-center justify-between gap-4">
              <div className="min-w-0">
                <p className="font-display truncate">{p.name}</p>
                <p className="font-mono text-[11px] text-dim">
                  {p.kind} · {p.preset_id} · {new Date(p.created_at).toLocaleString()}
                </p>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                {p.files.filter((f) => f.role === 'output').map((f) => (
                  <a key={f.id} href={api.downloadUrl(f.download_url)} download
                    className="font-mono text-xs text-signal underline">download</a>
                ))}
                <Btn variant="danger" className="px-2 py-1 text-xs" onClick={() => del(p.id)}>del</Btn>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
