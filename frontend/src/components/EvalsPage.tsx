import { Activity, BarChart3, RefreshCw, Server, ShieldCheck } from 'lucide-react'
import type { Metrics } from '../types'

export function EvalsPage({
  metrics,
  evalSummary,
  onRefresh,
}: {
  metrics: Metrics | null
  evalSummary: Record<string, unknown> | null
  onRefresh: () => void
}) {
  const soapCalls = metrics?.soap?.calls_on_token ?? 0
  const soapMax = metrics?.soap?.max_calls ?? 20
  const soapPct = Math.min(100, Math.round((soapCalls / Math.max(1, soapMax)) * 100))
  const evalAvailable = Boolean(evalSummary?.available)

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-slate-900 dark:text-white">
            <BarChart3 className="h-5 w-5 text-teal-600 dark:text-teal-400" />
            Evals &amp; System Health
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Reproducible gold-set accuracy, cost per claim, latency, SOAP session telemetry, and policy rules matrix.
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

      {/* Telemetry Grid */}
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs dark:border-slate-800 dark:bg-[#0c1a2a]">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900 dark:text-white">
              <Server className="h-4 w-4 text-cyan-600 dark:text-cyan-400" />
              SOAP Core Adapter Telemetry
            </h3>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                metrics?.soap?.has_active_token
                  ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300'
                  : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
              }`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${metrics?.soap?.has_active_token ? 'bg-emerald-500' : 'bg-slate-400'}`} />
              {metrics?.soap?.has_active_token ? 'Active Session' : 'Idle'}
            </span>
          </div>

          <div className="mt-4">
            <div className="flex justify-between text-xs text-slate-500 dark:text-slate-400">
              <span>Token Call Budget</span>
              <span className="tabular-nums font-semibold text-slate-800 dark:text-slate-200">
                {soapCalls} / {soapMax} calls
              </span>
            </div>
            <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
              <div
                className="h-full rounded-full bg-gradient-to-r from-teal-500 to-cyan-500 transition-all duration-500"
                style={{ width: `${soapPct}%` }}
              />
            </div>
          </div>

          <dl className="mt-5 grid grid-cols-2 gap-3 text-xs">
            <div className="rounded-xl bg-slate-50 p-3 dark:bg-slate-800/50">
              <dt className="text-slate-500 dark:text-slate-400">Total Logins</dt>
              <dd className="mt-0.5 text-lg font-bold tabular-nums text-slate-900 dark:text-white">
                {metrics?.soap?.total_logins ?? 0}
              </dd>
            </div>
            <div className="rounded-xl bg-slate-50 p-3 dark:bg-slate-800/50">
              <dt className="text-slate-500 dark:text-slate-400">Auto-Retries</dt>
              <dd className="mt-0.5 text-lg font-bold tabular-nums text-slate-900 dark:text-white">
                {metrics?.soap?.total_retries ?? 0}
              </dd>
            </div>
            <div className="col-span-2 rounded-xl bg-slate-50 p-3 dark:bg-slate-800/50">
              <dt className="text-slate-500 dark:text-slate-400">Sandbox Endpoint</dt>
              <dd className="mt-0.5 font-mono text-[11px] text-slate-700 dark:text-slate-300 truncate">
                {metrics?.soap?.endpoint || '—'}
              </dd>
            </div>
          </dl>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs dark:border-slate-800 dark:bg-[#0c1a2a]">
          <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900 dark:text-white">
            <Activity className="h-4 w-4 text-teal-600 dark:text-teal-400" />
            Latest Reproducible Eval (G1)
          </h3>
          {!evalAvailable ? (
            <div className="mt-4 rounded-xl border border-dashed border-slate-300 bg-slate-50 p-6 text-center dark:border-slate-700 dark:bg-slate-900/40">
              <p className="text-xs font-medium text-slate-700 dark:text-slate-300">
                No eval run saved yet.
              </p>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                Add your free <code className="rounded bg-slate-200/70 px-1 dark:bg-slate-800">GEMINI_API_KEY</code> in{' '}
                <code className="rounded bg-slate-200/70 px-1 dark:bg-slate-800">.env</code> and run:
              </p>
              <pre className="mt-3 rounded-lg bg-slate-900 p-2.5 text-left text-[11px] text-teal-300">
                .venv/bin/python evals/run_eval.py 20
              </pre>
            </div>
          ) : (
            <pre className="mt-4 max-h-60 overflow-auto rounded-xl bg-slate-50 p-3 text-xs text-slate-700 dark:bg-slate-900 dark:text-slate-300">
              {JSON.stringify(evalSummary, null, 2)}
            </pre>
          )}
        </div>
      </div>

      {/* Policy Rules Matrix */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs dark:border-slate-800 dark:bg-[#0c1a2a]">
        <div className="border-b border-slate-200 px-6 py-4 dark:border-slate-800">
          <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900 dark:text-white">
            <ShieldCheck className="h-4 w-4 text-teal-600 dark:text-teal-400" />
            Declarative Policy Rules Matrix (backend/app/policies.json)
          </h3>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            All rupee calculations execute deterministically from this config — zero LLM arithmetic.
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-xs dark:divide-slate-800">
            <thead className="bg-slate-50 text-left font-semibold uppercase tracking-wide text-slate-500 dark:bg-slate-900/50 dark:text-slate-400">
              <tr>
                <th className="px-6 py-3">Plan</th>
                <th className="px-6 py-3">Room Limit (4.1)</th>
                <th className="px-6 py-3">ICU Limit (4.1)</th>
                <th className="px-6 py-3">Cataract Sub-limit (4.3)</th>
                <th className="px-6 py-3">Co-pay (6.1)</th>
                <th className="px-6 py-3">Waiting Periods (3.1 / 3.2)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
              {[
                ['Starr Smart Health', '1% of SI / day', '2% of SI / day', '₹40,000 / eye', '10% if age ≥ 61', '30d / 24m'],
                ['Starr Family Floater', '₹6,000 / day', '₹12,000 / day', '₹35,000 / eye', 'None (0%)', '30d / 24m'],
                ['Starr Senior Care', '₹5,000 / day', '₹10,000 / day', '₹30,000 / eye', '20% all claims', '30d / 24m'],
              ].map((row) => (
                <tr key={row[0]} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                  <td className="px-6 py-3 font-semibold text-slate-900 dark:text-white">{row[0]}</td>
                  <td className="px-6 py-3 tabular-nums text-slate-700 dark:text-slate-300">{row[1]}</td>
                  <td className="px-6 py-3 tabular-nums text-slate-700 dark:text-slate-300">{row[2]}</td>
                  <td className="px-6 py-3 tabular-nums text-teal-700 dark:text-teal-300 font-medium">{row[3]}</td>
                  <td className="px-6 py-3 text-slate-700 dark:text-slate-300">{row[4]}</td>
                  <td className="px-6 py-3 text-slate-500 dark:text-slate-400">{row[5]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
