import { useEffect, useState } from 'react'
import { Download, Trash2, FolderOpen } from 'lucide-react'
import { api } from '../lib'
import { Skeleton, EmptyState, Btn, useToast, CategoryIcon } from './ui'

function Stat({ label, value, sub, loading }) {
  return (
    <div className="panel p-5">
      <p className="label">{label}</p>
      {loading ? (
        <>
          <Skeleton className="h-8 w-20 mt-2" />
          <Skeleton className="h-3 w-28 mt-2" />
        </>
      ) : (
        <>
          <p className="font-display text-3xl font-semibold mt-2 tabular-nums">{value}</p>
          {sub && <p className="text-xs text-dim mt-1">{sub}</p>}
        </>
      )}
    </div>
  )
}

const KIND_CATEGORY = { upload: 'natural', tts: 'narrator', clone: 'custom', realtime: 'gaming' }

export default function Dashboard({ refreshKey, onGoStudio }) {
  const toast = useToast()
  const [dash, setDash] = useState(null)
  const [projects, setProjects] = useState(null)   // null = loading

  const load = () => {
    api.dashboard().then(setDash).catch(() => toast.error('Could not load usage stats'))
    api.projects().then(setProjects).catch(() => setProjects([]))
  }
  useEffect(load, [refreshKey])  // eslint-disable-line

  async function del(id) {
    try {
      await api.delProject(id)
      toast.success('Project deleted.')
      load()
    } catch (e) { toast.error(e.message) }
  }

  const u = dash?.usage
  const lim = dash?.limits
  const fmt = (n) => (n === -1 ? '∞' : n)
  const loading = !dash

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        <Stat loading={loading} label="PLAN" value={(dash?.plan || '').toUpperCase()}
          sub={lim && `${fmt(lim.conversions)} conversions / mo`} />
        <Stat loading={loading} label="CONVERSIONS" value={u?.conversions_this_month}
          sub={lim && `of ${fmt(lim.conversions)} this month`} />
        <Stat loading={loading} label="STORAGE" value={u && `${u.storage_mb}MB`}
          sub={lim && `of ${fmt(lim.storage_mb)}MB`} />
        <Stat loading={loading} label="PROJECTS" value={u?.projects} sub="saved" />
      </div>

      <div className="panel p-5 sm:p-6">
        <p className="label mb-4">PROJECT HISTORY</p>

        {projects === null && (
          <div className="space-y-3">
            {[0, 1, 2].map((i) => (
              <div key={i} className="flex items-center justify-between gap-4">
                <div className="flex-1">
                  <Skeleton className="h-4 w-1/2 mb-2" />
                  <Skeleton className="h-3 w-1/3" />
                </div>
                <Skeleton className="h-8 w-24" />
              </div>
            ))}
          </div>
        )}

        {projects?.length === 0 && (
          <EmptyState icon={FolderOpen} title="No projects yet"
            hint="Convert an upload, generate speech, or clone a voice — everything you make lands here for download."
            action={<Btn onClick={onGoStudio}>Open the Studio</Btn>} />
        )}

        {projects?.length > 0 && (
          <div className="divide-y divide-line">
            {projects.map((p) => (
              <div key={p.id} className="py-3 flex items-center justify-between gap-3 sm:gap-4">
                <div className="min-w-0 flex items-center gap-3">
                  <span className="w-8 h-8 shrink-0 rounded-lg border border-line flex items-center justify-center">
                    <CategoryIcon category={KIND_CATEGORY[p.kind] || 'natural'} className="text-dim" />
                  </span>
                  <div className="min-w-0">
                    <p className="font-display truncate text-sm sm:text-base">{p.name}</p>
                    <p className="font-mono text-[11px] text-dim truncate">
                      {p.kind} · {p.preset_id} · {new Date(p.created_at).toLocaleString()}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  {p.files.filter((f) => f.role === 'output').slice(0, 1).map((f) => (
                    <a key={f.id} href={api.downloadUrl(f.download_url)} download
                      aria-label={`Download ${p.name}`}
                      className="p-2 rounded-lg text-dim hover:text-vu transition-colors duration-fast">
                      <Download size={15} />
                    </a>
                  ))}
                  <button onClick={() => del(p.id)} aria-label={`Delete ${p.name}`}
                    className="p-2 rounded-lg text-dim hover:text-clip transition-colors duration-fast">
                    <Trash2 size={15} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
