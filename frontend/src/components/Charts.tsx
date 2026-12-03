// Dependency-free charts (SVG / CSS): small, accessible, and easy to explain.
export interface Slice {
  label: string
  value: number
  color: string
}

export function DonutChart({ data, centerLabel }: { data: Slice[]; centerLabel: string }) {
  const total = data.reduce((s, d) => s + d.value, 0)
  const r = 52
  const c = 2 * Math.PI * r
  let offset = 0
  return (
    <div className="flex flex-wrap items-center gap-6">
      <svg viewBox="0 0 140 140" className="h-36 w-36 shrink-0" role="img" aria-label={`${centerLabel}: ${total}`}>
        <circle cx="70" cy="70" r={r} fill="none" stroke="#e2e8f0" strokeWidth="18" />
        {total > 0 &&
          data.map((d) => {
            const len = (d.value / total) * c
            const el = (
              <circle
                key={d.label}
                cx="70" cy="70" r={r} fill="none" stroke={d.color} strokeWidth="18"
                strokeDasharray={`${len} ${c - len}`} strokeDashoffset={-offset}
                transform="rotate(-90 70 70)"
              />
            )
            offset += len
            return el
          })}
        <text x="70" y="68" textAnchor="middle" className="fill-slate-900 text-2xl font-semibold">{total}</text>
        <text x="70" y="86" textAnchor="middle" className="fill-slate-500 text-[10px]">{centerLabel}</text>
      </svg>
      <ul className="space-y-1.5 text-sm">
        {data.map((d) => (
          <li key={d.label} className="flex items-center gap-2">
            <span className="h-2.5 w-2.5 rounded-sm" style={{ background: d.color }} />
            <span className="w-20 text-slate-600">{d.label}</span>
            <span className="font-semibold tabular-nums text-slate-900">{d.value}</span>
            <span className="text-xs text-slate-400">{total ? Math.round((d.value / total) * 100) : 0}%</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function BarList({ data }: { data: Slice[] }) {
  const max = Math.max(1, ...data.map((d) => d.value))
  return (
    <ul className="space-y-3">
      {data.map((d) => (
        <li key={d.label}>
          <div className="mb-1 flex justify-between text-sm">
            <span className="text-slate-600">{d.label}</span>
            <span className="font-semibold tabular-nums text-slate-900">{d.value}</span>
          </div>
          <div className="h-2.5 rounded-full bg-slate-100">
            <div className="h-2.5 rounded-full" style={{ width: `${(d.value / max) * 100}%`, background: d.color }} />
          </div>
        </li>
      ))}
    </ul>
  )
}
