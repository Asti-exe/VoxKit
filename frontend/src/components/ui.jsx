export function VU({ active = true, bars = 14, className = '' }) {
  return (
    <div className={`flex items-end gap-[3px] h-8 ${className}`} aria-hidden>
      {Array.from({ length: bars }).map((_, i) => (
        <span
          key={i}
          className="bar w-[3px] rounded-full"
          style={{
            height: '100%',
            background: 'linear-gradient(180deg,#22d3ee,#7c5cff)',
            animationDelay: `${(i % 7) * 0.09}s`,
            animationPlayState: active ? 'running' : 'paused',
            opacity: active ? 1 : 0.35,
          }}
        />
      ))}
    </div>
  )
}

export function Btn({ children, className = '', variant = 'solid', ...p }) {
  const base = 'font-mono text-sm px-4 py-2 rounded-lg transition disabled:opacity-40 disabled:cursor-not-allowed'
  const styles = {
    solid: 'bg-signal text-white hover:brightness-110',
    ghost: 'chip text-dim hover:text-white',
    danger: 'chip text-hot hover:bg-hot/10',
  }
  return <button className={`${base} ${styles[variant]} ${className}`} {...p}>{children}</button>
}

export function VoiceCard({ v, selected, onClick }) {
  return (
    <button
      onClick={onClick}
      className={`text-left p-3 rounded-xl border transition ${
        selected ? 'border-signal bg-signal/10' : 'border-line hover:border-signal2/60'
      }`}
    >
      <div className="flex items-center justify-between">
        <span className="font-display font-medium">{v.name}</span>
        <span className="font-mono text-[10px] uppercase tracking-wider text-dim">{v.category}</span>
      </div>
      <p className="text-xs text-dim mt-1 leading-snug">{v.description}</p>
    </button>
  )
}
