import type { LucideIcon } from 'lucide-react'

export function StatCard({
  label, value, icon: Icon, hint, tone = 'default',
}: {
  label: string
  value: number | string
  icon: LucideIcon
  hint?: string
  tone?: 'default' | 'danger'
}) {
  const danger = tone === 'danger'
  return (
    <div className={`rounded-lg border bg-white p-4 shadow-sm ${danger ? 'border-red-300' : 'border-slate-200'}`}>
      <div className="flex items-center justify-between">
        <p className="text-sm font-medium text-slate-500">{label}</p>
        <span className={`rounded-md p-1.5 ${danger ? 'bg-red-50 text-red-600' : 'bg-navy-50 text-navy-700'}`}>
          <Icon size={16} />
        </span>
      </div>
      <p className={`mt-2 text-3xl font-semibold tabular-nums ${danger ? 'text-red-700' : 'text-slate-900'}`}>{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  )
}
