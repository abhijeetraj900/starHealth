import { useState } from 'react'
import { History, RefreshCw, Search } from 'lucide-react'
import type { AuditLog } from '../types'

export function AuditPage({ logs, onRefresh }: { logs: AuditLog[]; onRefresh: () => void }) {
  const [query, setQuery] = useState('')
  const [actorFilter, setActorFilter] = useState('all')
  const [expandedId, setExpandedId] = useState<number | null>(null)

  const actors = Array.from(new Set(logs.map((l) => l.actor)))
  const filtered = logs.filter((l) => {
    if (actorFilter !== 'all' && l.actor !== actorFilter) return false
    if (!query.trim()) return true
    const q = query.toLowerCase()
    return (
      (l.claim_id || '').toLowerCase().includes(q) ||
      l.action.toLowerCase().includes(q) ||
      l.actor.toLowerCase().includes(q) ||
      JSON.stringify(l.details).toLowerCase().includes(q)
    )
  })

  const actorBadge = (actor: string) => {
    if (actor.includes('officer') || actor === 'Priya Nair')
      return 'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:ring-emerald-800'
    if (actor.includes('soap'))
      return 'bg-cyan-50 text-cyan-700 ring-cyan-200 dark:bg-cyan-950/50 dark:text-cyan-300 dark:ring-cyan-800'
    if (actor.includes('eval'))
      return 'bg-purple-50 text-purple-700 ring-purple-200 dark:bg-purple-950/50 dark:text-purple-300 dark:ring-purple-800'
    return 'bg-slate-100 text-slate-700 ring-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:ring-slate-700'
  }

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-slate-900 dark:text-white">
            <History className="h-5 w-5 text-teal-600 dark:text-teal-400" />
            Audit Trail
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Append-only log of every automated extraction, rule run, SOAP call, and human override ({filtered.length} events).
          </p>
        </div>
        <button
          onClick={onRefresh}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 transition hover:bg-slate-50 dark:border-slate-700 dark:bg-[#0c1a2a] dark:text-slate-200 dark:hover:bg-slate-800"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {/* Search & Actor Filter */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by claim ID, action, or payload..."
            className="w-full rounded-xl border border-slate-200 bg-white py-2 pl-9 pr-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20 dark:border-slate-700 dark:bg-[#0c1a2a] dark:text-slate-100"
          />
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {['all', ...actors].map((a) => (
            <button
              key={a}
              onClick={() => setActorFilter(a)}
              className={`rounded-full px-3 py-1.5 text-xs font-medium transition ${
                actorFilter === a
                  ? 'bg-teal-600 text-white'
                  : 'bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50 dark:bg-[#0c1a2a] dark:text-slate-300 dark:ring-slate-700 dark:hover:bg-slate-800'
              }`}
            >
              {a}
            </button>
          ))}
        </div>
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs dark:border-slate-800 dark:bg-[#0c1a2a]">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-xs dark:divide-slate-800">
            <thead className="bg-slate-50 text-left font-semibold uppercase tracking-wide text-slate-500 dark:bg-slate-900/50 dark:text-slate-400">
              <tr>
                <th className="px-4 py-3">Timestamp</th>
                <th className="px-4 py-3">Claim</th>
                <th className="px-4 py-3">Actor</th>
                <th className="px-4 py-3">Action</th>
                <th className="px-4 py-3">Details (click row to expand)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
              {filtered.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-10 text-center text-slate-500 dark:text-slate-400">
                    No matching audit events found.
                  </td>
                </tr>
              ) : (
                filtered.map((l) => {
                  const isOpen = expandedId === l.id
                  return (
                    <tr
                      key={l.id}
                      onClick={() => setExpandedId(isOpen ? null : l.id)}
                      className="cursor-pointer transition hover:bg-slate-50 dark:hover:bg-slate-800/40"
                    >
                      <td className="px-4 py-3 whitespace-nowrap text-slate-500 dark:text-slate-400 tabular-nums">
                        {new Date(l.created_at).toLocaleString()}
                      </td>
                      <td className="px-4 py-3 font-semibold text-slate-900 dark:text-white">
                        {l.claim_id || '—'}
                      </td>
                      <td className="px-4 py-3">
                        <span className={`inline-flex rounded-full px-2.5 py-0.5 text-[11px] font-medium ring-1 ring-inset ${actorBadge(l.actor)}`}>
                          {l.actor}
                        </span>
                      </td>
                      <td className="px-4 py-3 font-mono text-teal-700 dark:text-teal-300">{l.action}</td>
                      <td className="px-4 py-3 text-slate-600 dark:text-slate-300 max-w-md">
                        {isOpen ? (
                          <pre className="whitespace-pre-wrap rounded-lg bg-slate-50 p-2 text-[11px] dark:bg-slate-900">
                            {JSON.stringify(l.details, null, 2)}
                          </pre>
                        ) : (
                          <div className="truncate">{JSON.stringify(l.details)}</div>
                        )}
                      </td>
                    </tr>
                  )
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
