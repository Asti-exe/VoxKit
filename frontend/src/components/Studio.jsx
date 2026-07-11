import { useEffect, useRef, useState } from 'react'
import { UploadCloud, FileAudio, Type, Volume2, Loader2, Square } from 'lucide-react'
import { api } from '../lib'
import { Btn, VoiceCard, ClipPlayer, useToast, CategoryIcon } from './ui'

const GROUP_ORDER = ['female', 'male', 'accent', 'character', 'custom',
  'cartoon', 'anime', 'gaming', 'robot', 'narrator']
const MAX_TTS = 2000

export default function Studio({ onDone }) {
  const toast = useToast()
  const [lib, setLib] = useState({ builtin: [], custom: [], tts: [] })
  const [sel, setSel] = useState('male_deep')
  const [tab, setTab] = useState('upload')
  const [file, setFile] = useState(null)
  const [fileUrl, setFileUrl] = useState(null)      // object URL for A/B
  const [drag, setDrag] = useState(false)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const previews = useRef(new Map())                // voiceId -> objectURL
  const [previewing, setPreviewing] = useState(null)   // id being generated
  const playerRef = useRef(null)                    // currently playing preview

  useEffect(() => { api.voices().then(setLib).catch(() => toast.error('Could not load voice library')) }, [])  // eslint-disable-line

  const voices = tab === 'tts'
    ? [...(lib.tts || []), ...(lib.custom || [])]
    : (lib.builtin || [])

  function switchTab(k) {
    setTab(k); setResult(null)
    const list = k === 'tts' ? (lib.tts || []) : (lib.builtin || [])
    if (list.length && !list.some((v) => v.id === sel)) setSel(list[0].id)
  }

  function pickFile(f) {
    if (!f) return
    if (fileUrl) URL.revokeObjectURL(fileUrl)
    setFile(f); setFileUrl(URL.createObjectURL(f)); setResult(null)
  }

  async function run() {
    setBusy(true); setResult(null)
    try {
      const r = tab === 'upload'
        ? await api.convert(file, sel, file?.name)
        : await api.tts(text, sel)
      setResult(r); onDone?.()
      toast.success(tab === 'upload' ? 'Conversion ready.' : 'Speech generated.')
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  // Per-voice preview: synthesizes a short line once per voice (counts as one
  // conversion), then caches the audio locally for instant replay.
  async function preview(vid, e) {
    e.stopPropagation()
    playerRef.current?.pause()
    if (previews.current.has(vid)) {
      playerRef.current = new Audio(previews.current.get(vid))
      playerRef.current.play()
      return
    }
    setPreviewing(vid)
    try {
      const r = await api.tts('Hey there! This is how I sound.', vid)
      const res = await fetch(api.downloadUrl(r.download_url))
      const url = URL.createObjectURL(await res.blob())
      previews.current.set(vid, url)
      playerRef.current = new Audio(url)
      playerRef.current.play()
    } catch (e2) { toast.error(`Preview failed: ${e2.message}`) }
    finally { setPreviewing(null) }
  }

  const selVoice = voices.find((v) => v.id === sel)
  const cats = [...new Set(voices.map((v) => v.category))]
    .sort((a, b) => (GROUP_ORDER.indexOf(a) + 99) - (GROUP_ORDER.indexOf(b) + 99))

  const library = (
    <div className="space-y-4">
      {cats.map((c) => (
        <div key={c}>
          <p className="label mb-2 flex items-center gap-1.5">
            <CategoryIcon category={c} size={11} /> {c}
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-1 gap-2">
            {voices.filter((v) => v.category === c).map((v) => (
              <VoiceCard key={v.id} v={v} selected={sel === v.id} onClick={() => setSel(v.id)}
                trailing={tab === 'tts' && (
                  <button onClick={(e) => preview(v.id, e)} aria-label={`Preview ${v.name}`}
                    disabled={previewing !== null}
                    className="p-1.5 rounded-md text-dim hover:text-vu transition-colors duration-fast disabled:opacity-40">
                    {previewing === v.id
                      ? <Loader2 size={13} className="animate-spin" />
                      : <Volume2 size={13} />}
                  </button>
                )} />
            ))}
          </div>
        </div>
      ))}
    </div>
  )

  return (
    <div className="grid lg:grid-cols-[1fr_340px] gap-6 items-start">
      <div className="panel p-5 sm:p-6">
        <div className="flex gap-1 mb-6 font-mono text-sm" role="tablist" aria-label="Conversion mode">
          {[['upload', 'Upload', FileAudio], ['tts', 'Text to speech', Type]].map(([k, l, I]) => (
            <button key={k} role="tab" aria-selected={tab === k} onClick={() => switchTab(k)}
              className={`flex items-center gap-2 px-3 py-1.5 border-b-2 transition-colors duration-fast ${
                tab === k ? 'border-vu text-bone' : 'border-transparent text-dim hover:text-bone'}`}>
              <I size={14} aria-hidden /> {l}
            </button>
          ))}
        </div>

        {tab === 'upload' ? (
          <label
            onDragOver={(e) => { e.preventDefault(); setDrag(true) }}
            onDragLeave={() => setDrag(false)}
            onDrop={(e) => { e.preventDefault(); setDrag(false); pickFile(e.dataTransfer.files?.[0]) }}
            className={`block border border-dashed rounded-xl p-8 sm:p-10 text-center cursor-pointer
              transition-colors duration-fast ${drag ? 'border-vu bg-vu/5' : 'border-line hover:border-dim'}`}>
            <input type="file" accept="audio/*" className="sr-only" aria-label="Choose an audio file"
              onChange={(e) => pickFile(e.target.files?.[0])} />
            <UploadCloud size={26} className={`mx-auto mb-3 ${drag ? 'text-vu' : 'text-dim'}`} aria-hidden />
            <p className="font-display">
              {file ? file.name : drag ? 'Drop it' : 'Drop or choose an audio file'}
            </p>
            <p className="text-xs text-dim mt-1 font-mono">
              {file ? `${(file.size / 1048576).toFixed(1)} MB` : 'wav · mp3 · flac · ogg · m4a — up to 25MB'}
            </p>
          </label>
        ) : (
          <div>
            <textarea value={text} onChange={(e) => setText(e.target.value.slice(0, MAX_TTS))} rows={6}
              placeholder="Type what the selected voice should say…"
              aria-label="Text to speak"
              className="chip w-full p-4 rounded-xl text-sm resize-none leading-relaxed" />
            <div className="flex items-center justify-between mt-2">
              <span className="font-mono text-[11px] text-dim inline-flex items-center gap-1.5">
                {selVoice && <><CategoryIcon category={selVoice.category} size={11} /> {selVoice.name}</>}
              </span>
              <span className={`font-mono text-[11px] tabular-nums ${text.length > MAX_TTS * 0.9 ? 'text-vu' : 'text-dim'}`}>
                {text.length}/{MAX_TTS}
              </span>
            </div>
          </div>
        )}

        <div className="flex items-center gap-3 mt-6">
          <Btn onClick={run} busy={busy}
            disabled={busy || (tab === 'upload' ? !file : !text.trim())}>
            {busy ? 'Converting' : 'Convert voice'}
          </Btn>
          {!busy && selVoice && (
            <span className="font-mono text-xs text-dim truncate">→ {selVoice.name}</span>
          )}
        </div>

        {busy && (
          <div className="mt-6 chip rounded-xl p-4" role="status" aria-label="Converting">
            <div className="skeleton h-3 w-1/3 mb-3" />
            <div className="skeleton h-12 w-full" />
          </div>
        )}

        {result && !busy && (
          <div className="mt-6">
            <p className="label mb-2">{tab === 'upload' && fileUrl ? 'A/B COMPARE' : 'RESULT'}</p>
            <ClipPlayer
              sources={tab === 'upload' && fileUrl
                ? [{ label: 'Original', url: fileUrl },
                   { label: 'Converted', url: api.downloadUrl(result.download_url) }]
                : [{ label: 'Converted', url: api.downloadUrl(result.download_url) }]} />
            <a href={api.downloadUrl(result.download_url)} download
              className="inline-block mt-3 font-mono text-xs text-vu underline underline-offset-4">
              Download .wav
            </a>
          </div>
        )}
      </div>

      <aside className="panel p-4 sm:p-5">
        <p className="label mb-4">VOICE LIBRARY</p>
        <div className="lg:max-h-[62vh] lg:overflow-y-auto lg:pr-1">{library}</div>
      </aside>
    </div>
  )
}
