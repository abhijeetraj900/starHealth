import { useEffect, useState, useCallback, FormEvent } from 'react'
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  BarChart3,
  CheckCircle2,
  Clock,
  FileText,
  History,
  Home,
  MessageSquare,
  Moon,
  RefreshCw,
  Search,
  Send,
  ShieldAlert,
  Sparkles,
  Sun,
  Upload,
  X,
} from 'lucide-react'
import { StarrLogo } from './components/Logo'
import { HomePage } from './components/HomePage'
import { AuditPage } from './components/AuditPage'
import { EvalsPage } from './components/EvalsPage'
import type { AuditLog, ClaimRecord, DecisionType, Metrics } from './types'

type Tab = 'home' | 'queue' | 'audit' | 'evals'

const INR = (n: number | null | undefined) =>
  n == null ? '—' : `₹${Math.round(n).toLocaleString('en-IN')}`

const DECISION_STYLES: Record<string, string> = {
  approve:
    'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:ring-emerald-800',
  partial:
    'bg-amber-50 text-amber-800 ring-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:ring-amber-800',
  query:
    'bg-sky-50 text-sky-700 ring-sky-200 dark:bg-sky-950/60 dark:text-sky-300 dark:ring-sky-800',
  reject:
    'bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:ring-rose-800',
}

function Badge({ label, tone = 'slate' }: { label: string; tone?: string }) {
  const styles: Record<string, string> = {
    emerald:
      'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:ring-emerald-800',
    teal:
      'bg-teal-50 text-teal-700 ring-teal-200 dark:bg-teal-950/60 dark:text-teal-300 dark:ring-teal-800',
    amber:
      'bg-amber-50 text-amber-800 ring-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:ring-amber-800',
    blue:
      'bg-sky-50 text-sky-700 ring-sky-200 dark:bg-sky-950/60 dark:text-sky-300 dark:ring-sky-800',
    rose:
      'bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:ring-rose-800',
    slate:
      'bg-slate-100 text-slate-700 ring-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:ring-slate-700',
  }
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${styles[tone] || styles.slate}`}>
      {label}
    </span>
  )
}

function DecisionBadge({ decision }: { decision?: string | null }) {
  if (!decision) return <span className="text-slate-400 text-xs">—</span>
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold uppercase tracking-wide ring-1 ring-inset ${DECISION_STYLES[decision] || 'bg-slate-100 text-slate-700 ring-slate-200 dark:bg-slate-800 dark:text-slate-300'}`}>
      {decision}
    </span>
  )
}

export default function App() {
  const [dark, setDark] = useState<boolean>(() => {
    const saved = localStorage.getItem('starr-theme')
    if (saved) return saved === 'dark'
    return window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false
  })
  const [tab, setTab] = useState<Tab>('home')
  const [claims, setClaims] = useState<ClaimRecord[]>([])
  const [metrics, setMetrics] = useState<Metrics | null>(null)
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([])
  const [evalSummary, setEvalSummary] = useState<Record<string, unknown> | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [selectedClaim, setSelectedClaim] = useState<ClaimRecord | null>(null)
  const [showUpload, setShowUpload] = useState(false)
  const [filterDecision, setFilterDecision] = useState<string>('all')
  const [searchQuery, setSearchQuery] = useState('')
  const [toast, setToast] = useState<string | null>(null)

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark)
    localStorage.setItem('starr-theme', dark ? 'dark' : 'light')
  }, [dark])

  const notify = useCallback((msg: string) => {
    setToast(msg)
    setTimeout(() => setToast(null), 3500)
  }, [])

  const refreshQueue = useCallback(async () => {
    const [cRes, mRes] = await Promise.all([fetch('/api/claims'), fetch('/api/metrics')])
    if (cRes.ok) setClaims(await cRes.json())
    if (mRes.ok) setMetrics(await mRes.json())
  }, [])

  const refreshClaim = useCallback(async (id: string) => {
    const res = await fetch(`/api/claims/${encodeURIComponent(id)}`)
    if (res.ok) setSelectedClaim(await res.json())
  }, [])

  const refreshAudit = useCallback(async () => {
    const res = await fetch('/api/audit?limit=150')
    if (res.ok) setAuditLogs(await res.json())
  }, [])

  const refreshEvals = useCallback(async () => {
    const res = await fetch('/api/evals/summary')
    if (res.ok) setEvalSummary(await res.json())
  }, [])

  useEffect(() => {
    refreshQueue()
    const timer = setInterval(() => {
      refreshQueue()
    }, 2500)
    return () => clearInterval(timer)
  }, [refreshQueue])

  useEffect(() => {
    if (!selectedId) {
      setSelectedClaim(null)
      return
    }
    refreshClaim(selectedId)
    const timer = setInterval(() => {
      refreshClaim(selectedId)
    }, 1500)
    return () => clearInterval(timer)
  }, [selectedId, refreshClaim])

  useEffect(() => {
    if (tab === 'audit') refreshAudit()
    if (tab === 'evals') refreshEvals()
  }, [tab, refreshAudit, refreshEvals])

  useEffect(() => {
    if (selectedId) refreshClaim(selectedId)
    else setSelectedClaim(null)
  }, [selectedId, refreshClaim])

  const seedSample = async () => {
    const res = await fetch('/api/claims/seed-sample?count=5', { method: 'POST' })
    if (res.ok) {
      const data = await res.json()
      notify(`Queued ${data.count} sample claims (${data.queued.join(', ')})`)
      refreshQueue()
      setTab('queue')
    } else {
      const err = await res.json().catch(() => ({ detail: 'Seed failed' }))
      notify(err.detail || 'Could not seed sample claims')
    }
  }

  const filteredClaims = claims.filter((c) => {
    if (filterDecision === 'flagged' && (c.result?.fraud_flags?.length ?? 0) === 0) return false
    if (filterDecision !== 'all' && filterDecision !== 'flagged') {
      const d = c.final_decision || c.result?.decision
      if (d !== filterDecision) return false
    }
    if (!searchQuery.trim()) return true
    const q = searchQuery.toLowerCase()
    return (
      c.claim_id.toLowerCase().includes(q) ||
      c.policy_number.toLowerCase().includes(q) ||
      (c.result?.fields?.patient_name || '').toLowerCase().includes(q) ||
      (c.result?.fields?.diagnosis || '').toLowerCase().includes(q)
    )
  })

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 transition-colors duration-300 dark:bg-[#07111c] dark:text-slate-100">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/85 backdrop-blur-md transition-colors duration-300 dark:border-slate-800/80 dark:bg-[#091523]/85">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-2.5 sm:px-6">
          <button
            onClick={() => {
              setTab('home')
              setSelectedId(null)
            }}
            className="flex items-center gap-2.5 min-w-0 text-left group"
          >
            <div className="shrink-0 transition-transform duration-200 group-hover:scale-105">
              <StarrLogo size={36} />
            </div>
            <div className="min-w-0 hidden sm:block">
              <h1 className="truncate text-sm font-bold tracking-tight text-slate-900 dark:text-white">
                Starr Health
              </h1>
              <p className="truncate text-[11px] font-medium text-teal-600 dark:text-teal-400">
                Claims Copilot
              </p>
            </div>
          </button>

          <nav className="flex items-center gap-1 rounded-xl bg-slate-100 p-1 shrink-0 dark:bg-slate-800/80">
            {([
              ['home', 'Home', Home],
              ['queue', 'Queue', FileText],
              ['audit', 'Audit', History],
              ['evals', 'Evals', BarChart3],
            ] as const).map(([key, label, Icon]) => (
              <button
                key={key}
                onClick={() => {
                  setTab(key)
                  setSelectedId(null)
                }}
                className={`inline-flex whitespace-nowrap items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all duration-200 ${
                  tab === key && !selectedId
                    ? 'bg-white text-teal-700 shadow-xs dark:bg-[#0c1a2a] dark:text-teal-300'
                    : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {label}
              </button>
            ))}
          </nav>

          <div className="flex items-center gap-2 shrink-0">
            <button
              onClick={() => setDark((v) => !v)}
              title={dark ? 'Switch to light theme' : 'Switch to dark theme'}
              className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 transition hover:bg-slate-50 hover:text-teal-600 dark:border-slate-700 dark:bg-slate-800 dark:text-amber-300 dark:hover:bg-slate-700"
            >
              {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <button
              onClick={seedSample}
              className="hidden md:inline-flex whitespace-nowrap items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <Sparkles className="h-3.5 w-3.5 text-teal-500" />
              Seed
            </button>
            <button
              onClick={() => setShowUpload(true)}
              className="inline-flex whitespace-nowrap items-center gap-1.5 rounded-lg bg-teal-600 px-3 py-1.5 text-xs font-semibold text-white shadow-xs transition hover:-translate-y-0.5 hover:bg-teal-700"
            >
              <Upload className="h-3.5 w-3.5" />
              New Claim
            </button>
          </div>
        </div>
      </header>

      {toast && (
        <div className="fixed bottom-4 right-4 z-50 animate-scale-in rounded-xl bg-slate-900 px-4 py-2.5 text-xs font-medium text-white shadow-lg ring-1 ring-teal-500/40 dark:bg-teal-600">
          {toast}
        </div>
      )}

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        {selectedId && selectedClaim ? (
          <ClaimWorkbench
            key={selectedClaim.claim_id}
            claim={selectedClaim}
            onBack={() => {
              setSelectedId(null)
              setTab('queue')
            }}
            onRefresh={() => refreshClaim(selectedId)}
            notify={notify}
          />
        ) : tab === 'home' ? (
          <HomePage
            claims={claims}
            metrics={metrics}
            onOpenQueue={(f) => {
              if (f) setFilterDecision(f)
              setTab('queue')
            }}
            onOpenClaim={(id) => setSelectedId(id)}
            onOpenUpload={() => setShowUpload(true)}
            onOpenEvals={() => setTab('evals')}
          />
        ) : tab === 'queue' ? (
          <div className="space-y-6 animate-fade-in">
            {/* KPI Strip */}
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              <KpiCard
                label="Total Claims"
                value={String(metrics?.total_claims ?? 0)}
                sub={`${metrics?.by_status?.processing ?? 0} processing · ${metrics?.by_status?.queued ?? 0} queued`}
                icon={FileText}
                tone="teal"
              />
              <KpiCard
                label="Fraud / Quality Alerts"
                value={String(metrics?.flagged_claims ?? 0)}
                sub="Clause 7.4 review queue"
                icon={ShieldAlert}
                tone="rose"
              />
              <KpiCard
                label="Avg Copilot Latency"
                value={metrics?.avg_processing_ms ? `${(metrics.avg_processing_ms / 1000).toFixed(1)}s` : '—'}
                sub="vs 4-day manual turnaround"
                icon={Clock}
                tone="blue"
              />
              <KpiCard
                label="Synced to SOAP Core"
                value={String(metrics?.soap_synced_claims ?? 0)}
                sub={`${metrics?.soap?.total_logins ?? 0} logins · ${metrics?.soap?.total_retries ?? 0} retries`}
                icon={Activity}
                tone="emerald"
              />
            </div>

            {/* Search & Filters */}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-1.5">
                {['all', 'approve', 'partial', 'query', 'reject', 'flagged'].map((f) => (
                  <button
                    key={f}
                    onClick={() => setFilterDecision(f)}
                    className={`rounded-full px-3 py-1.5 text-xs font-medium capitalize transition ${
                      filterDecision === f
                        ? 'bg-teal-600 text-white shadow-xs'
                        : 'bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50 dark:bg-[#0c1a2a] dark:text-slate-300 dark:ring-slate-700 dark:hover:bg-slate-800'
                    }`}
                  >
                    {f}
                  </button>
                ))}
              </div>
              <div className="flex items-center gap-2">
                <div className="relative">
                  <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
                  <input
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search claim, patient..."
                    className="w-48 rounded-lg border border-slate-200 bg-white py-1.5 pl-8 pr-2.5 text-xs focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20 dark:border-slate-700 dark:bg-[#0c1a2a] dark:text-slate-100"
                  />
                </div>
                <button
                  onClick={refreshQueue}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:text-slate-900 dark:border-slate-700 dark:bg-[#0c1a2a] dark:text-slate-300"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            {/* Queue Table */}
            <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs dark:border-slate-800 dark:bg-[#0c1a2a]">
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-sm dark:divide-slate-800">
                  <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wide text-slate-500 dark:bg-slate-900/50 dark:text-slate-400">
                    <tr>
                      <th className="px-4 py-3">Claim</th>
                      <th className="px-4 py-3">Patient / Diagnosis</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3 text-right">Billed</th>
                      <th className="px-4 py-3 text-right">Payable</th>
                      <th className="px-4 py-3">Decision</th>
                      <th className="px-4 py-3">Flags</th>
                      <th className="px-4 py-3">Core SOAP</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                    {filteredClaims.length === 0 ? (
                      <tr>
                        <td colSpan={8} className="px-4 py-12 text-center text-sm text-slate-500 dark:text-slate-400">
                          No matching claims. Upload files or click <strong>Seed</strong>.
                        </td>
                      </tr>
                    ) : (
                      filteredClaims.map((c) => {
                        const res = c.result
                        const decision = c.final_decision || res?.decision
                        const payable = c.final_payable_amount ?? res?.payable_amount
                        return (
                          <tr
                            key={c.claim_id}
                            onClick={() => setSelectedId(c.claim_id)}
                            className="cursor-pointer transition duration-150 hover:bg-teal-50/40 dark:hover:bg-teal-950/20"
                          >
                            <td className="px-4 py-3">
                              <div className="font-semibold text-slate-900 dark:text-white">{c.claim_id}</div>
                              <div className="text-xs text-slate-500 dark:text-slate-400">{c.policy_number}</div>
                            </td>
                            <td className="px-4 py-3">
                              <div className="font-medium text-slate-800 dark:text-slate-200">{res?.fields?.patient_name || '—'}</div>
                              <div className="text-xs text-slate-500 dark:text-slate-400">{res?.fields?.diagnosis || `${c.files.length} files`}</div>
                            </td>
                            <td className="px-4 py-3">
                              {c.status === 'ready' ? (
                                <Badge label="ready" tone="teal" />
                              ) : c.status === 'failed' ? (
                                <Badge label="failed" tone="rose" />
                              ) : (
                                <div className="space-y-1">
                                  <Badge label={`${c.stage} (${c.progress}%)`} tone="blue" />
                                  <div className="h-1 w-24 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                                    <div className="h-full bg-teal-500 transition-all" style={{ width: `${c.progress}%` }} />
                                  </div>
                                </div>
                              )}
                            </td>
                            <td className="px-4 py-3 text-right tabular-nums text-slate-700 dark:text-slate-300">
                              {INR(res?.total_billed)}
                            </td>
                            <td className="px-4 py-3 text-right tabular-nums font-bold text-slate-900 dark:text-white">
                              {INR(payable)}
                            </td>
                            <td className="px-4 py-3">
                              <div className="flex items-center gap-1.5">
                                <DecisionBadge decision={decision} />
                                {c.reviewed_at && (
                                  <span title="Human reviewed" className="text-emerald-600 dark:text-emerald-400">
                                    <CheckCircle2 className="h-3.5 w-3.5" />
                                  </span>
                                )}
                              </div>
                            </td>
                            <td className="px-4 py-3">
                              <div className="flex flex-wrap gap-1">
                                {(res?.fraud_flags || []).map((flag) => (
                                  <Badge key={flag} label={flag.replace('_', ' ')} tone="rose" />
                                ))}
                              </div>
                            </td>
                            <td className="px-4 py-3 text-xs text-slate-500 dark:text-slate-400">
                              {c.soap_reference_number ? (
                                <span className="font-medium text-emerald-700 dark:text-emerald-400">{c.soap_reference_number}</span>
                              ) : (
                                'Pending'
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
        ) : tab === 'audit' ? (
          <AuditPage logs={auditLogs} onRefresh={refreshAudit} />
        ) : (
          <EvalsPage metrics={metrics} evalSummary={evalSummary} onRefresh={refreshEvals} />
        )}
      </main>

      {/* Footer */}
      <footer className="mt-12 border-t border-slate-200/70 py-6 dark:border-slate-800/70">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-4 text-xs text-slate-500 sm:px-6 dark:text-slate-400">
          <div className="flex items-center gap-2">
            <StarrLogo size={20} />
            <span className="font-medium text-slate-700 dark:text-slate-300">Starr Health Claims Copilot</span>
            <span>· Rules-first adjudication</span>
          </div>
          <div>India data residency ready (ap-south-1 / on-prem Docker Compose)</div>
        </div>
      </footer>

      {showUpload && (
        <UploadModal
          onClose={() => setShowUpload(false)}
          onUploaded={(cid) => {
            setShowUpload(false)
            notify(`Queued claim ${cid}`)
            refreshQueue()
            setSelectedId(cid)
          }}
        />
      )}
    </div>
  )
}

function KpiCard({
  label,
  value,
  sub,
  icon: Icon,
  tone = 'teal',
}: {
  label: string
  value: string
  sub: string
  icon: typeof FileText
  tone?: string
}) {
  const iconBg: Record<string, string> = {
    teal: 'bg-teal-50 text-teal-600 dark:bg-teal-950/60 dark:text-teal-400',
    rose: 'bg-rose-50 text-rose-600 dark:bg-rose-950/60 dark:text-rose-400',
    blue: 'bg-sky-50 text-sky-600 dark:bg-sky-950/60 dark:text-sky-400',
    emerald: 'bg-emerald-50 text-emerald-600 dark:bg-emerald-950/60 dark:text-emerald-400',
  }
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs transition duration-200 hover:-translate-y-0.5 hover:shadow-md dark:border-slate-800 dark:bg-[#0c1a2a]">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-medium text-slate-500 dark:text-slate-400">{label}</p>
          <p className="mt-1 text-2xl font-bold tabular-nums text-slate-900 dark:text-white">{value}</p>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">{sub}</p>
        </div>
        <div className={`rounded-xl p-2.5 ${iconBg[tone] || iconBg.teal}`}>
          <Icon className="h-4 w-4" />
        </div>
      </div>
    </div>
  )
}

function ClaimWorkbench({
  claim,
  onBack,
  onRefresh,
  notify,
}: {
  claim: ClaimRecord
  onBack: () => void
  onRefresh: () => void
  notify: (msg: string) => void
}) {
  const res = claim.result
  const [activePage, setActivePage] = useState<{ file_name: string; page_index: number } | null>(
    claim.pages?.[0] ? { file_name: claim.pages[0].file_name, page_index: claim.pages[0].page_index } : null,
  )
  const [highlightedField, setHighlightedField] = useState<string | null>(null)
  const [decision, setDecision] = useState<DecisionType>((claim.final_decision || res?.decision || 'partial') as DecisionType)
  const [payable, setPayable] = useState<string>(String(claim.final_payable_amount ?? res?.payable_amount ?? 0))
  const [reason, setReason] = useState<string>(claim.override_reason || '')
  const [busy, setBusy] = useState(false)
  const [chatOpen, setChatOpen] = useState(false)
  const [chatQ, setChatQ] = useState('')
  const [chatHistory, setChatHistory] = useState<Array<{ q: string; a: string }>>([])

  useEffect(() => {
    if (!activePage && claim.pages?.[0]) {
      setActivePage({ file_name: claim.pages[0].file_name, page_index: claim.pages[0].page_index })
    }
    if (res) {
      setDecision((claim.final_decision || res.decision) as DecisionType)
      setPayable(String(claim.final_payable_amount ?? res.payable_amount))
    }
  }, [claim.claim_id, claim.pages, claim.final_decision, claim.final_payable_amount, res])

  const jumpToField = (fieldKey: string) => {
    const src = res?.field_sources?.[fieldKey]
    if (src) {
      setActivePage({ file_name: src.file_name, page_index: src.page_index })
      setHighlightedField(fieldKey)
    }
  }

  const saveDecision = async () => {
    if (!reason.trim()) {
      notify('Please enter a reason before saving your decision or override.')
      return
    }
    setBusy(true)
    try {
      const r = await fetch(`/api/claims/${encodeURIComponent(claim.claim_id)}/override`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          decision,
          payable_amount: Number(payable) || 0,
          reason: reason.trim(),
          officer_name: 'Priya Nair',
        }),
      })
      if (r.ok) {
        notify('Decision logged to audit trail')
        onRefresh()
      } else {
        const err = await r.json().catch(() => ({ detail: 'Save failed' }))
        notify(err.detail || 'Save failed')
      }
    } finally {
      setBusy(false)
    }
  }

  const syncSoap = async () => {
    setBusy(true)
    try {
      const r = await fetch(`/api/claims/${encodeURIComponent(claim.claim_id)}/sync-soap`, { method: 'POST' })
      const data = await r.json()
      if (r.ok) {
        notify(`SOAP synced: ${data.reference_number} (${data.idempotent_replay ? 'idempotent hit' : data.status})`)
        onRefresh()
      } else {
        notify(data.detail || 'SOAP sync failed')
      }
    } finally {
      setBusy(false)
    }
  }

  const reconcileSoap = async () => {
    setBusy(true)
    try {
      const r = await fetch(`/api/claims/${encodeURIComponent(claim.claim_id)}/reconcile-soap`, { method: 'POST' })
      const data = await r.json()
      if (r.ok) {
        notify(`Core status: ${data.status} ${data.reference_number || ''}`)
        onRefresh()
      } else {
        notify(data.detail || 'Reconcile failed')
      }
    } finally {
      setBusy(false)
    }
  }

  const askChat = async (e: FormEvent) => {
    e.preventDefault()
    if (!chatQ.trim()) return
    const q = chatQ.trim()
    setChatQ('')
    const r = await fetch(`/api/claims/${encodeURIComponent(claim.claim_id)}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: q }),
    })
    if (r.ok) {
      const data = await r.json()
      setChatHistory((h) => [...h, { q, a: data.answer }])
    }
  }

  const currentPageObj = claim.pages?.find(
    (p) => p.file_name === activePage?.file_name && p.page_index === activePage?.page_index,
  )

  return (
    <div className="space-y-4 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <button
            onClick={onBack}
            className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-[#0c1a2a] dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Queue
          </button>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-lg font-bold text-slate-900 dark:text-white">{claim.claim_id}</h2>
              <DecisionBadge decision={claim.final_decision || res?.decision} />
              {claim.soap_reference_number && <Badge label={`SOAP: ${claim.soap_reference_number}`} tone="emerald" />}
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Policy {claim.policy_number} · {claim.policy?.plan || 'Plan pending'} · Sum Insured {INR(claim.policy?.sum_insured)}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setChatOpen((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-[#0c1a2a] dark:text-slate-200"
          >
            <MessageSquare className="h-3.5 w-3.5 text-teal-600 dark:text-teal-400" />
            Claim Chat
          </button>
          <button
            disabled={busy}
            onClick={reconcileSoap}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-[#0c1a2a] dark:text-slate-200"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Reconcile
          </button>
          <button
            disabled={busy || !res}
            onClick={syncSoap}
            className="inline-flex items-center gap-1.5 rounded-xl bg-teal-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" />
            Push to SOAP
          </button>
        </div>
      </div>

      {/* Live Processing / Failed Status Banner */}
      {(claim.status === 'queued' || claim.status === 'processing') && (
        <div className="rounded-2xl border border-teal-200 bg-teal-50/80 p-5 shadow-xs animate-fade-in dark:border-teal-800/70 dark:bg-teal-950/40">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-600/15 text-teal-600 dark:bg-teal-500/20 dark:text-teal-300">
                <RefreshCw className="h-5 w-5 animate-spin" />
              </div>
              <div>
                <h3 className="text-sm font-bold text-teal-900 dark:text-teal-100">
                  Processing claim documents… ({claim.progress}%)
                </h3>
                <p className="text-xs text-teal-700 dark:text-teal-300">
                  Current step: <span className="font-semibold capitalize">{claim.stage.replace('_', ' ')}</span> · Auto-refreshing live
                </p>
              </div>
            </div>
            <Badge label={`${claim.files.length} files queued`} tone="teal" />
          </div>
          <div className="mt-4 h-2.5 overflow-hidden rounded-full bg-teal-100 dark:bg-teal-900/70">
            <div
              className="h-full rounded-full bg-gradient-to-r from-teal-500 via-cyan-500 to-teal-500 transition-all duration-500"
              style={{ width: `${Math.max(8, claim.progress)}%` }}
            />
          </div>
          <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-5 text-[11px]">
            {[
              ['queued', 'Queued', 0],
              ['downloading', 'Files Ready', 10],
              ['extracting', 'OCR & Vision', 30],
              ['fraud_checks', 'Fraud Checks', 82],
              ['adjudicating', 'Rules Engine', 92],
            ].map(([key, label, minProg]) => {
              const active = claim.stage === key || (key === 'extracting' && claim.stage.startsWith('extracting'))
              const done = !active && claim.progress > Number(minProg)
              return (
                <div
                  key={String(key)}
                  className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 font-medium transition ${
                    active
                      ? 'border-teal-500 bg-white text-teal-700 shadow-xs dark:bg-[#0c1a2a] dark:text-teal-300'
                      : done
                      ? 'border-emerald-200 bg-emerald-50/80 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300'
                      : 'border-teal-200/50 bg-white/40 text-slate-500 dark:border-slate-800 dark:bg-slate-900/30 dark:text-slate-500'
                  }`}
                >
                  {done ? (
                    <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                  ) : active ? (
                    <RefreshCw className="h-3.5 w-3.5 shrink-0 animate-spin" />
                  ) : (
                    <span className="h-2 w-2 rounded-full bg-slate-300 dark:bg-slate-600 shrink-0" />
                  )}
                  <span className="truncate">{label}</span>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {claim.status === 'failed' && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-4 dark:border-rose-900/70 dark:bg-rose-950/40">
          <div className="flex items-center gap-2 text-sm font-semibold text-rose-800 dark:text-rose-200">
            <AlertTriangle className="h-4 w-4" />
            Processing failed
          </div>
          <p className="mt-1 text-xs text-rose-700 dark:text-rose-300">
            {claim.error || 'An error occurred while extracting or adjudicating this claim.'}
          </p>
        </div>
      )}

      {/* Fraud alerts */}
      {res?.fraud_details && res.fraud_details.length > 0 && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-4 dark:border-rose-900/70 dark:bg-rose-950/40">
          <div className="flex items-center gap-2 text-sm font-semibold text-rose-800 dark:text-rose-200">
            <AlertTriangle className="h-4 w-4" />
            Fraud &amp; Document Quality Signals (Clause 7.4)
          </div>
          <ul className="mt-2 space-y-1 text-xs text-rose-700 dark:text-rose-300">
            {res.fraud_details.map((fd, i) => (
              <li key={i}>
                <strong>{fd.flag}</strong>: {fd.message}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Split Pane */}
      <div className="grid gap-4 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-7">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-[#0c1a2a]">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-base font-semibold text-slate-900 dark:text-white">
                Extracted Fields
                <span className="ml-2 text-xs font-normal text-slate-500 dark:text-slate-400">
                  click any card to jump to source page
                </span>
              </h3>
              <span className="rounded-full bg-teal-50 px-3 py-1 text-xs font-semibold text-teal-700 ring-1 ring-inset ring-teal-200 dark:bg-teal-950/60 dark:text-teal-300 dark:ring-teal-800">
                Clauses: {res?.policy_clauses?.join(', ') || '—'}
              </span>
            </div>
            <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {[
                ['patient_name', 'Patient', res?.fields?.patient_name || '—'],
                ['admission_date', 'Admitted', res?.fields?.admission_date || '—'],
                ['discharge_date', 'Discharged', res?.fields?.discharge_date || '—'],
                ['diagnosis', 'Diagnosis', res?.fields?.diagnosis || '—'],
                ['total_billed', 'Total Billed', INR(res?.total_billed)],
                ['hospital_name', 'Hospital', res?.fields?.hospital_name || '—'],
              ].map(([key, label, value]) => {
                const src = res?.field_sources?.[key]
                return (
                  <button
                    key={key}
                    onClick={() => jumpToField(key)}
                    className={`rounded-xl border p-3.5 text-left transition duration-150 ${
                      highlightedField === key
                        ? 'border-teal-500 bg-teal-50/70 ring-1 ring-teal-500 dark:bg-teal-950/40'
                        : 'border-slate-200 bg-slate-50/40 hover:border-teal-400 hover:bg-teal-50/30 dark:border-slate-800 dark:bg-slate-900/30 dark:hover:border-teal-600 dark:hover:bg-teal-950/20'
                    }`}
                  >
                    <div className="text-xs font-medium text-slate-500 dark:text-slate-400">{label}</div>
                    <div className="mt-1 truncate text-[15px] font-semibold text-slate-900 dark:text-white">{value}</div>
                    <div className="mt-2 inline-flex max-w-full items-center gap-1.5 rounded-md bg-teal-50 px-2 py-0.5 text-xs font-medium text-teal-700 dark:bg-teal-950/60 dark:text-teal-300">
                      <FileText className="h-3 w-3 shrink-0" />
                      <span className="truncate">
                        {src ? `${src.file_name} (${src.page_type})` : 'No source link'}
                      </span>
                    </div>
                  </button>
                )
              })}
            </div>
          </section>

          {res && (
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-[#0c1a2a]">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-base font-semibold text-slate-900 dark:text-white">
                  Deterministic Adjudication Breakdown
                </h3>
                <div className="text-right">
                  <div className="text-xs font-medium text-slate-500 dark:text-slate-400">Recommended Payable</div>
                  <div className="text-2xl font-bold tabular-nums text-teal-600 dark:text-teal-400">
                    {INR(res.payable_amount)}
                  </div>
                </div>
              </div>
              <p className="mt-3 rounded-xl border border-slate-200/70 bg-slate-50 px-4 py-3 text-[13px] leading-relaxed text-slate-700 dark:border-slate-800 dark:bg-slate-900/50 dark:text-slate-200">
                {res.clause_reasoning}
              </p>

              <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
                {[
                  ['Non-payables (5.1)', res.non_payable_deduction],
                  ['Proportionate (4.2)', res.proportionate_deduction],
                  ['Sub-limit (4.3)', res.sub_limit_deduction],
                  ['Co-pay (6.1)', res.copay_deduction],
                ].map(([label, val]) => {
                  const num = Number(val) || 0
                  return (
                    <div
                      key={String(label)}
                      className={`rounded-xl border p-3 ${
                        num > 0
                          ? 'border-rose-200 bg-rose-50/70 dark:border-rose-900/60 dark:bg-rose-950/30'
                          : 'border-slate-200/70 bg-slate-50 dark:border-slate-800 dark:bg-slate-900/40'
                      }`}
                    >
                      <div className="text-xs font-medium text-slate-600 dark:text-slate-300">{label}</div>
                      <div
                        className={`mt-1 text-base font-bold tabular-nums ${
                          num > 0 ? 'text-rose-600 dark:text-rose-400' : 'text-slate-500 dark:text-slate-400'
                        }`}
                      >
                        {num > 0 ? `-${INR(num)}` : '₹0'}
                      </div>
                    </div>
                  )
                })}
              </div>

              <div className="mt-5 overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800">
                <table className="min-w-full divide-y divide-slate-200 text-[13px] dark:divide-slate-800">
                  <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-900/60 dark:text-slate-300">
                    <tr>
                      <th className="px-4 py-3">Line Item</th>
                      <th className="px-4 py-3 text-right">Billed</th>
                      <th className="px-4 py-3 text-right">Deducted</th>
                      <th className="px-4 py-3 text-right">Payable</th>
                      <th className="px-4 py-3">Clause / Reason</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                    {res.line_items.map((li, i) => {
                      const catTone =
                        li.category === 'non_payable'
                          ? 'bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:ring-rose-800'
                          : ['room_rent', 'nursing', 'doctor', 'surgeon', 'anaesthetist', 'ot'].includes(li.category)
                          ? 'bg-teal-50 text-teal-700 ring-teal-200 dark:bg-teal-950/60 dark:text-teal-300 dark:ring-teal-800'
                          : 'bg-sky-50 text-sky-700 ring-sky-200 dark:bg-sky-950/60 dark:text-sky-300 dark:ring-sky-800'
                      return (
                        <tr
                          key={i}
                          onClick={() => li.file_name && setActivePage({ file_name: li.file_name, page_index: li.page_index })}
                          className="cursor-pointer transition hover:bg-teal-50/40 dark:hover:bg-teal-950/20"
                        >
                          <td className="px-4 py-3">
                            <div className="font-semibold text-slate-900 dark:text-white">{li.description}</div>
                            <span className={`mt-1 inline-flex rounded-md px-2 py-0.5 text-[11px] font-medium uppercase tracking-wide ring-1 ring-inset ${catTone}`}>
                              {li.category.replace('_', ' ')}
                            </span>
                          </td>
                          <td className="px-4 py-3 text-right tabular-nums text-slate-700 dark:text-slate-200">
                            {INR(li.billed_amount)}
                          </td>
                          <td className={`px-4 py-3 text-right tabular-nums ${li.deducted_amount > 0 ? 'font-semibold text-rose-600 dark:text-rose-400' : 'text-slate-400'}`}>
                            {li.deducted_amount > 0 ? `-${INR(li.deducted_amount)}` : '₹0'}
                          </td>
                          <td className="px-4 py-3 text-right tabular-nums font-bold text-slate-900 dark:text-white">
                            {INR(li.payable_amount)}
                          </td>
                          <td className="px-4 py-3 leading-snug text-slate-600 dark:text-slate-300">
                            {li.reason}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-[#0c1a2a]">
            <h3 className="text-base font-semibold text-slate-900 dark:text-white">Officer Decision / Override</h3>
            <div className="mt-4 grid gap-3 sm:grid-cols-3">
              <div>
                <label className="text-xs font-medium text-slate-600 dark:text-slate-300">Decision</label>
                <select
                  value={decision}
                  onChange={(e) => setDecision(e.target.value as DecisionType)}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                >
                  <option value="approve">Approve</option>
                  <option value="partial">Partial</option>
                  <option value="query">Query</option>
                  <option value="reject">Reject</option>
                </select>
              </div>
              <div>
                <label className="text-xs font-medium text-slate-600 dark:text-slate-300">Payable Amount (₹)</label>
                <input
                  type="number"
                  value={payable}
                  onChange={(e) => setPayable(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm tabular-nums dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                />
              </div>
              <div className="flex items-end">
                <button
                  disabled={busy}
                  onClick={saveDecision}
                  className="w-full rounded-xl bg-emerald-600 px-3 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-700 disabled:opacity-50"
                >
                  Save &amp; Log Decision
                </button>
              </div>
            </div>
            <div className="mt-3">
              <label className="text-xs font-medium text-slate-600 dark:text-slate-300">
                Reason (mandatory for audit trail)
              </label>
              <textarea
                rows={2}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="e.g., Confirmed room rent cap per clause 4.1; approved after verifying discharge summary."
                className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              />
            </div>
          </section>
        </div>

        {/* Right: Document Viewer */}
        <div className="space-y-4 lg:col-span-5">
          <section className="sticky top-20 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-[#0c1a2a]">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-900 dark:text-white">Source Documents</h3>
              {currentPageObj && (
                <Badge
                  label={`${currentPageObj.page_type}${currentPageObj.is_handwritten ? ' · handwritten' : ''}`}
                  tone="teal"
                />
              )}
            </div>

            <div className="mt-3 flex gap-1.5 overflow-x-auto pb-2">
              {(claim.pages || []).map((p) => {
                const isActive =
                  activePage?.file_name === p.file_name && activePage?.page_index === p.page_index
                return (
                  <button
                    key={`${p.file_name}-${p.page_index}`}
                    onClick={() => setActivePage({ file_name: p.file_name, page_index: p.page_index })}
                    className={`shrink-0 rounded-xl border px-3 py-2 text-left text-xs transition ${
                      isActive
                        ? 'border-teal-600 bg-teal-600 text-white shadow-xs'
                        : 'border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200'
                    }`}
                  >
                    <div className="font-semibold tracking-wide">{p.page_type.toUpperCase()}</div>
                    <div className="mt-0.5 opacity-85">{p.file_name}</div>
                  </button>
                )
              })}
            </div>

            {activePage ? (
              <div className="mt-2 overflow-hidden rounded-xl border border-slate-200 bg-slate-100 dark:border-slate-700 dark:bg-slate-900">
                <img
                  src={`/api/claims/${encodeURIComponent(claim.claim_id)}/pages/${encodeURIComponent(activePage.file_name)}/${activePage.page_index}`}
                  alt={activePage.file_name}
                  className="max-h-[540px] w-full object-contain animate-fade-in"
                />
              </div>
            ) : (
              <div className="mt-4 rounded-xl border border-dashed border-slate-300 p-10 text-center text-xs text-slate-500 dark:border-slate-700">
                Document previews will appear once extraction completes.
              </div>
            )}

            {chatOpen && (
              <div className="mt-4 animate-scale-in rounded-xl border border-teal-200 bg-teal-50/50 p-3 dark:border-teal-900/70 dark:bg-teal-950/30">
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-xs font-semibold text-teal-900 dark:text-teal-200">
                    Grounded Officer Chat (Bonus)
                  </span>
                  <button onClick={() => setChatOpen(false)} className="text-slate-400 hover:text-slate-600">
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
                <div className="max-h-48 space-y-2 overflow-y-auto text-xs">
                  {chatHistory.length === 0 && (
                    <p className="text-slate-500 dark:text-slate-400">
                      Ask about deductions, dates, prescriptions, or policy clauses on this claim.
                    </p>
                  )}
                  {chatHistory.map((item, idx) => (
                    <div key={idx} className="space-y-1">
                      <div className="font-semibold text-slate-800 dark:text-slate-200">Q: {item.q}</div>
                      <div className="rounded-lg bg-white p-2 text-slate-700 dark:bg-slate-900 dark:text-slate-300">
                        {item.a}
                      </div>
                    </div>
                  ))}
                </div>
                <form onSubmit={askChat} className="mt-2 flex gap-1.5">
                  <input
                    value={chatQ}
                    onChange={(e) => setChatQ(e.target.value)}
                    placeholder="Why was nursing deducted?"
                    className="flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                  />
                  <button className="rounded-lg bg-teal-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-700">
                    Ask
                  </button>
                </form>
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  )
}

function UploadModal({ onClose, onUploaded }: { onClose: () => void; onUploaded: (claimId: string) => void }) {
  const [policyNumber, setPolicyNumber] = useState('STH2400074')
  const [claimId, setClaimId] = useState('')
  const [selectedFiles, setSelectedFiles] = useState<File[]>([])
  const [isDragging, setIsDragging] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const addFiles = (fileList: FileList | null) => {
    if (!fileList) return
    const next = [...selectedFiles]
    Array.from(fileList).forEach((f) => {
      if (!next.some((x) => x.name === f.name && x.size === f.size)) {
        next.push(f)
      }
    })
    setSelectedFiles(next)
    setError(null)
  }

  const removeFile = (idx: number) => {
    setSelectedFiles((prev) => prev.filter((_, i) => i !== idx))
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (selectedFiles.length === 0) {
      setError('Please choose at least one PDF, JPG, or PNG claim document.')
      return
    }
    setSubmitting(true)
    setError(null)
    try {
      const fd = new FormData()
      fd.append('policy_number', policyNumber)
      if (claimId.trim()) fd.append('claim_id', claimId.trim())
      selectedFiles.forEach((f) => fd.append('files', f))
      const res = await fetch('/api/claims/upload', { method: 'POST', body: fd })
      if (res.ok) {
        const data = await res.json()
        onUploaded(data.claim_id)
      } else {
        const err = await res.json().catch(() => ({ detail: 'Upload failed' }))
        setError(err.detail || 'Upload failed')
      }
    } catch {
      setError('Network error while uploading files. Please try again.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4 backdrop-blur-sm animate-fade-in">
      <form onSubmit={handleSubmit} className="w-full max-w-lg animate-scale-in rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl dark:border-slate-700 dark:bg-[#0c1a2a]">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-base font-bold text-slate-900 dark:text-white">Upload New Claim</h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Add hospital bill, discharge summary, prescriptions, lab reports, or ID card.
            </p>
          </div>
          <button type="button" onClick={onClose} className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 dark:hover:bg-slate-800 dark:hover:text-slate-200">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-4 space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="text-xs font-medium text-slate-700 dark:text-slate-300">Policy Number</label>
              <input
                required
                value={policyNumber}
                onChange={(e) => setPolicyNumber(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20 dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-700 dark:text-slate-300">Claim ID (optional)</label>
              <input
                value={claimId}
                onChange={(e) => setClaimId(e.target.value)}
                placeholder="Auto-generated if blank"
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20 dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              />
            </div>
          </div>

          <div>
            <label className="text-xs font-medium text-slate-700 dark:text-slate-300">
              Claim Documents (PDF, JPG, PNG)
            </label>
            <label
              onDragOver={(e) => {
                e.preventDefault()
                setIsDragging(true)
              }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={(e) => {
                e.preventDefault()
                setIsDragging(false)
                addFiles(e.dataTransfer.files)
              }}
              className={`mt-1.5 flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-4 py-7 text-center transition ${
                isDragging
                  ? 'border-teal-500 bg-teal-50 dark:bg-teal-950/40'
                  : 'border-slate-300 bg-slate-50/80 hover:border-teal-400 hover:bg-teal-50/40 dark:border-slate-600 dark:bg-slate-900/50 dark:hover:border-teal-500 dark:hover:bg-teal-950/25'
              }`}
            >
              <input
                type="file"
                multiple
                accept=".pdf,.jpg,.jpeg,.png"
                onChange={(e) => {
                  addFiles(e.target.files)
                  e.target.value = ''
                }}
                className="sr-only"
              />
              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-teal-100 text-teal-700 dark:bg-teal-900/60 dark:text-teal-300">
                <Upload className="h-5 w-5" />
              </div>
              <p className="mt-2.5 text-sm font-semibold text-slate-800 dark:text-slate-100">
                Drag &amp; drop claim files here
              </p>
              <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                PDFs, scanned bills, phone photos (JPG / PNG)
              </p>
              <span className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-teal-600 px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs transition hover:bg-teal-700">
                <FileText className="h-3.5 w-3.5" />
                Browse Files
              </span>
            </label>

            {selectedFiles.length > 0 && (
              <div className="mt-3 max-h-48 space-y-1.5 overflow-y-auto pr-1">
                {selectedFiles.map((f, i) => (
                  <div
                    key={`${f.name}-${i}`}
                    className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800/70"
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      <FileText className="h-3.5 w-3.5 shrink-0 text-teal-600 dark:text-teal-400" />
                      <span className="truncate font-medium text-slate-800 dark:text-slate-100">{f.name}</span>
                      <span className="shrink-0 text-[10px] text-slate-400">
                        {(f.size / 1024).toFixed(0)} KB
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => removeFile(i)}
                      className="ml-2 rounded p-0.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-950/50 dark:hover:text-rose-400"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}

            {error && (
              <p className="mt-2 text-xs font-medium text-rose-600 dark:text-rose-400">{error}</p>
            )}
          </div>
        </div>

        <div className="mt-5 flex items-center justify-between gap-2">
          <span className="text-xs text-slate-500 dark:text-slate-400">
            {selectedFiles.length > 0 ? `${selectedFiles.length} file(s) ready` : 'No files selected'}
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={submitting}
              onClick={onClose}
              className="rounded-xl border border-slate-200 px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              Cancel
            </button>
            <button
              disabled={submitting || selectedFiles.length === 0}
              className="inline-flex items-center gap-1.5 rounded-xl bg-teal-600 px-4 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-teal-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {submitting ? (
                <>
                  <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                  Uploading…
                </>
              ) : (
                <>
                  <Upload className="h-3.5 w-3.5" />
                  Queue Claim
                </>
              )}
            </button>
          </div>
        </div>
      </form>
    </div>
  )
}
