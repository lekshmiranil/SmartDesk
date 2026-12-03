// Backend timestamps are naive UTC ISO strings (no "Z"), so mark them as UTC before parsing.
const toDate = (iso: string) => new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + 'Z')

export function formatDate(iso: string): string {
  return toDate(iso).toLocaleString(undefined, {
    day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
  })
}

export function formatShortDate(iso: string): string {
  return toDate(iso).toLocaleString(undefined, { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })
}

export function formatDuration(hours: number | null): string {
  if (hours === null) return '-'
  if (hours < 1) return `${Math.max(1, Math.round(hours * 60))}m`
  if (hours < 48) return `${Math.floor(hours)}h`
  return `${Math.floor(hours / 24)}d ${Math.floor(hours % 24)}h`
}

export function hoursBetween(fromIso: string, toIso: string): number {
  return (toDate(toIso).getTime() - toDate(fromIso).getTime()) / 3_600_000
}

/** Elapsed time for the timeline: "<1m", "5m", "3h", "2d 4h". */
export function formatElapsed(hours: number): string {
  return hours * 60 < 1 ? '<1m' : formatDuration(hours)
}

export const statusLabel =(s: string) => s.replace('_', ' ').toLowerCase().replace(/^\w/, (c) => c.toUpperCase())

export const roleLabel = (r: string) =>
  ({ AGENT: 'Support Agent', MANAGER: 'Support Manager', ADMIN: 'Administrator' })[r] ?? r
