import { create } from 'zustand'

const API = import.meta.env.VITE_API || ''   // '' -> vite proxy in dev

export function token() { return localStorage.getItem('voxkit_token') || '' }

async function req(path, opts = {}) {
  const headers = { ...(opts.headers || {}) }
  const t = token()
  if (t) headers.Authorization = `Bearer ${t}`
  if (opts.json) { headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(opts.json); delete opts.json }
  const res = await fetch(API + path, { ...opts, headers })
  if (!res.ok) {
    let msg = res.statusText
    try { msg = (await res.json()).detail || msg } catch {}
    throw new Error(msg)
  }
  const ct = res.headers.get('content-type') || ''
  return ct.includes('application/json') ? res.json() : res
}

export const api = {
  register: (email, password) => req('/api/auth/register', { method: 'POST', json: { email, password } }),
  login: (email, password) => req('/api/auth/login', { method: 'POST', json: { email, password } }),
  me: () => req('/api/auth/me'),
  voices: () => req('/api/voices'),
  dashboard: () => req('/api/dashboard'),
  projects: () => req('/api/projects'),
  delProject: (id) => req(`/api/projects/${id}`, { method: 'DELETE' }),
  tts: (text, preset_id) => req('/api/tts', { method: 'POST', json: { text, preset_id } }),
  convert: (file, preset_id, project_name) => {
    const fd = new FormData()
    fd.append('file', file); fd.append('preset_id', preset_id); fd.append('project_name', project_name || file.name)
    return req('/api/convert', { method: 'POST', body: fd })
  },
  clone: (file, name, consent) => {
    const fd = new FormData()
    fd.append('file', file); fd.append('name', name); fd.append('consent', consent ? 'true' : 'false')
    return req('/api/voices/clone', { method: 'POST', body: fd })
  },
  downloadUrl: (url) => `${API}${url}${url.includes('?') ? '&' : '?'}token=${encodeURIComponent(token())}`,
}

export const useStore = create((set) => ({
  user: null,
  setUser: (user) => set({ user }),
  logout: () => { localStorage.removeItem('voxkit_token'); set({ user: null }) },
}))
