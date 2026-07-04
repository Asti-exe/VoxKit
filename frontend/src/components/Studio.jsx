import { useEffect, useState } from 'react'
import { api } from '../lib'
import { Btn, VoiceCard, VU } from './ui'

export default function Studio({ onDone }) {
  const [lib, setLib] = useState({ builtin: [], custom: [], tts: [] })
  const [sel, setSel] = useState('male_deep')
  const [tab, setTab] = useState('upload')
  const [file, setFile] = useState(null)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const [err, setErr] = useState('')

  useEffect(() => { api.voices().then(setLib).catch(() => {}) }, [])

  // Upload tab converts with the DSP presets; the TTS tab speaks with real
  // neural Piper voices (plus character effects and the user's clones).
  const voices = tab === 'tts'
    ? [...(lib.tts || []), ...(lib.custom || [])]
    : (lib.builtin || [])

  function switchTab(k) {
    setTab(k); setResult(null)
    const list = k === 'tts' ? (lib.tts || []) : (lib.builtin || [])
    if (list.length && !list.some((v) => v.id === sel)) setSel(list[0].id)
  }

  async function run() {
    setErr(''); setBusy(true); setResult(null)
    try {
      const r = tab === 'upload'
        ? await api.convert(file, sel, file?.name)
        : await api.tts(text, sel)
      setResult(r); onDone?.()
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  const cats = [...new Set(voices.map((v) => v.category))]

  return (
    <div className="grid lg:grid-cols-[1fr_320px] gap-6">
      <div className="panel p-6">
        <div className="flex gap-2 mb-6 font-mono text-sm">
          {[['upload', 'Upload'], ['tts', 'Text to speech']].map(([k, l]) => (
            <button key={k} onClick={() => switchTab(k)}
              className={`px-3 py-1.5 rounded-lg ${tab === k ? 'bg-signal text-white' : 'chip text-dim'}`}>{l}</button>
          ))}
        </div>

        {tab === 'upload' ? (
          <label className="block border border-dashed border-line rounded-xl p-10 text-center cursor-pointer hover:border-signal2/60 transition">
            <input type="file" accept="audio/*" className="hidden"
              onChange={(e) => setFile(e.target.files[0])} />
            <VU className="justify-center mb-4" active={!!file} />
            <p className="font-display">{file ? file.name : 'Drop or choose an audio file'}</p>
            <p className="text-xs text-dim mt-1">wav · mp3 · flac · ogg · m4a — up to 25MB</p>
          </label>
        ) : (
          <textarea value={text} onChange={(e) => setText(e.target.value)} rows={6}
            placeholder="Type what the selected voice should say…"
            className="chip w-full p-4 rounded-xl text-sm resize-none" />
        )}

        {err && <p className="text-hot text-xs mt-4 font-mono">{err}</p>}

        <div className="flex items-center gap-3 mt-6">
          <Btn onClick={run} disabled={busy || (tab === 'upload' ? !file : !text.trim())}>
            {busy ? 'Converting…' : 'Convert voice'}
          </Btn>
          <span className="font-mono text-xs text-dim">→ {voices.find((v) => v.id === sel)?.name}</span>
        </div>

        {result && (
          <div className="mt-6 p-4 chip rounded-xl">
            <p className="font-mono text-xs text-signal2 mb-3">CONVERSION READY</p>
            <audio controls src={api.downloadUrl(result.download_url)} className="w-full" />
            <a href={api.downloadUrl(result.download_url)} download
              className="inline-block mt-3 font-mono text-xs text-signal underline">Download .wav</a>
          </div>
        )}
      </div>

      <div className="panel p-5">
        <p className="font-mono text-xs text-dim mb-4 tracking-widest">VOICE LIBRARY</p>
        <div className="space-y-4 max-h-[60vh] overflow-y-auto pr-1">
          {cats.map((c) => (
            <div key={c}>
              <p className="font-mono text-[10px] uppercase text-dim mb-2">{c}</p>
              <div className="space-y-2">
                {voices.filter((v) => v.category === c).map((v) => (
                  <VoiceCard key={v.id} v={v} selected={sel === v.id} onClick={() => setSel(v.id)} />
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
