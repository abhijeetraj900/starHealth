import {
  Activity,
  ArrowRight,
  CheckCircle2,
  Clock,
  Cpu,
  FileSearch,
  Lock,
  ShieldAlert,
  ShieldCheck,
  Upload,
} from 'lucide-react'
import { StarrLogo } from './Logo'
import type { ClaimRecord, Metrics } from '../types'

const INR = (n: number | null | undefined) =>
  n == null ? '—' : `₹${Math.round(n).toLocaleString('en-IN')}`

export function HomePage({
  claims,
  metrics,
  onOpenQueue,
  onOpenClaim,
  onOpenUpload,
  onOpenEvals,
}: {
  claims: ClaimRecord[]
  metrics: Metrics | null
  onOpenQueue: (filter?: string) => void
  onOpenClaim: (id: string) => void
  onOpenUpload: () => void
  onOpenEvals: () => void
}) {
  const flagged = claims.filter((c) => (c.result?.fraud_flags?.length ?? 0) > 0).slice(0, 4)
  const totalPayable = claims.reduce(
    (sum, c) => sum + Number(c.final_payable_amount ?? c.result?.payable_amount ?? 0),
    0,
  )

  return (
    <div className="space-y-8 animate-fade-in">
      {/* Hero Banner */}
      <section className="relative overflow-hidden rounded-3xl border border-teal-200/60 bg-white shadow-sm dark:border-teal-900/50 dark:bg-[#0c1a2a]">
        <div className="hero-grid pointer-events-none absolute inset-0" />
        <div className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-teal-400/20 blur-3xl dark:bg-teal-500/15" />
        <div className="pointer-events-none absolute -bottom-24 -left-16 h-64 w-64 rounded-full bg-cyan-400/20 blur-3xl dark:bg-cyan-500/15" />

        <div className="relative grid gap-8 px-6 py-10 sm:px-10 sm:py-12 lg:grid-cols-12 lg:items-center">
          <div className="space-y-5 lg:col-span-7 animate-fade-up">
            <div className="inline-flex items-center gap-2 rounded-full border border-teal-200 bg-teal-50/90 px-3 py-1 text-xs font-medium text-teal-800 dark:border-teal-800/70 dark:bg-teal-950/60 dark:text-teal-300">
              <span className="h-2 w-2 rounded-full bg-teal-500 animate-pulse-ring" />
              Starr Health Claims Copilot · Live Ops Console
            </div>
            <h1 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl lg:text-5xl dark:text-white">
              Faster, explainable{' '}
              <span className="bg-gradient-to-r from-teal-600 to-cyan-600 bg-clip-text text-transparent dark:from-teal-400 dark:to-cyan-400">
                health claims
              </span>{' '}
              adjudication.
            </h1>
            <p className="max-w-2xl text-sm leading-relaxed text-slate-600 sm:text-base dark:text-slate-300">
              Async OCR &amp; vision ingestion, deterministic policy math kept strictly out of the LLM,
              automated fraud screening (Clause 7.4), source-linked officer review, and resilient legacy SOAP sync.
            </p>
            <div className="flex flex-wrap items-center gap-3 pt-1">
              <button
                onClick={() => onOpenQueue('all')}
                className="inline-flex items-center gap-2 rounded-xl bg-teal-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:-translate-y-0.5 hover:bg-teal-700 hover:shadow-md"
              >
                Open Claims Queue
                <ArrowRight className="h-4 w-4" />
              </button>
              <button
                onClick={onOpenUpload}
                className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-5 py-2.5 text-sm font-semibold text-slate-800 transition hover:-translate-y-0.5 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-100 dark:hover:bg-slate-800"
              >
                <Upload className="h-4 w-4 text-teal-600 dark:text-teal-400" />
                Upload Claim Files
              </button>
            </div>
          </div>

          <div className="lg:col-span-5 animate-fade-up stagger-2">
            <div className="rounded-2xl border border-slate-200/80 bg-white/90 p-5 shadow-md backdrop-blur dark:border-slate-700/70 dark:bg-[#091523]/90">
              <div className="flex items-center gap-3">
                <div className="animate-float-slow">
                  <StarrLogo size={48} />
                </div>
                <div>
                  <div className="text-xs font-medium uppercase tracking-wider text-teal-600 dark:text-teal-400">
                    Queue Snapshot
                  </div>
                  <div className="text-lg font-bold text-slate-900 dark:text-white">
                    {metrics?.total_claims ?? claims.length} Claims Ready
                  </div>
                </div>
              </div>
              <div className="mt-5 grid grid-cols-2 gap-3">
                <div className="rounded-xl bg-slate-50 p-3 dark:bg-slate-800/60">
                  <div className="text-xs text-slate-500 dark:text-slate-400">Total Payable</div>
                  <div className="mt-0.5 text-lg font-bold tabular-nums text-teal-700 dark:text-teal-300">
                    {INR(totalPayable)}
                  </div>
                </div>
                <div className="rounded-xl bg-rose-50/80 p-3 dark:bg-rose-950/40">
                  <div className="text-xs text-rose-600 dark:text-rose-300">Flagged (7.4)</div>
                  <div className="mt-0.5 text-lg font-bold tabular-nums text-rose-700 dark:text-rose-200">
                    {metrics?.flagged_claims ?? flagged.length}
                  </div>
                </div>
                <div className="rounded-xl bg-sky-50/80 p-3 dark:bg-sky-950/40">
                  <div className="text-xs text-sky-600 dark:text-sky-300">Approved</div>
                  <div className="mt-0.5 text-lg font-bold tabular-nums text-sky-700 dark:text-sky-200">
                    {metrics?.by_decision?.approve ?? 0}
                  </div>
                </div>
                <div className="rounded-xl bg-amber-50/80 p-3 dark:bg-amber-950/40">
                  <div className="text-xs text-amber-700 dark:text-amber-300">Partial</div>
                  <div className="mt-0.5 text-lg font-bold tabular-nums text-amber-800 dark:text-amber-200">
                    {metrics?.by_decision?.partial ?? 0}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 3-Step Pipeline */}
      <section className="space-y-4">
        <div className="flex items-end justify-between">
          <div>
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">How Every Claim Flows</h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              End-to-end automated preparation with deterministic math and full human oversight.
            </p>
          </div>
          <button
            onClick={onOpenEvals}
            className="text-xs font-semibold text-teal-600 hover:text-teal-700 dark:text-teal-400 dark:hover:text-teal-300"
          >
            View Evals &amp; SOAP Telemetry →
          </button>
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          {[
            {
              step: '01',
              title: 'Async Ingest & OCR',
              desc: 'Multi-file scanned PDFs, phone photos, and handwritten Hindi/English Rx classified & extracted with sha256 disk caching.',
              icon: FileSearch,
              color: 'bg-cyan-50 text-cyan-700 dark:bg-cyan-950/50 dark:text-cyan-300',
            },
            {
              step: '02',
              title: 'Rules Engine + Fraud Gate',
              desc: 'Pure Python computes non-payables (5.1), room-rent proportionate deductions (4.2), cataract sub-limits (4.3), and co-pay (6.1).',
              icon: Cpu,
              color: 'bg-teal-50 text-teal-700 dark:bg-teal-950/50 dark:text-teal-300',
            },
            {
              step: '03',
              title: 'Officer Review & SOAP Sync',
              desc: 'Source-linked fields, mandatory override reasons, append-only audit trail, and idempotent legacy SOAP core submission.',
              icon: ShieldCheck,
              color: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300',
            },
          ].map((item, i) => (
            <div
              key={item.step}
              className={`group rounded-2xl border border-slate-200 bg-white p-5 shadow-xs transition duration-200 hover:-translate-y-1 hover:border-teal-300 hover:shadow-md dark:border-slate-800 dark:bg-[#0c1a2a] dark:hover:border-teal-700 animate-fade-up stagger-${i + 1}`}
            >
              <div className="flex items-center justify-between">
                <div className={`rounded-xl p-2.5 ${item.color}`}>
                  <item.icon className="h-5 w-5" />
                </div>
                <span className="text-xs font-bold tracking-widest text-slate-300 dark:text-slate-600">
                  STEP {item.step}
                </span>
              </div>
              <h3 className="mt-4 text-sm font-bold text-slate-900 dark:text-white">{item.title}</h3>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-600 dark:text-slate-400">{item.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Flagged Claims + Trust Strip */}
      <section className="grid gap-4 lg:grid-cols-12">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-7 dark:border-slate-800 dark:bg-[#0c1a2a]">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-rose-500" />
              <h3 className="text-sm font-bold text-slate-900 dark:text-white">Priority Fraud &amp; Quality Queue</h3>
            </div>
            <button
              onClick={() => onOpenQueue('flagged')}
              className="text-xs font-medium text-teal-600 hover:underline dark:text-teal-400"
            >
              See all flagged
            </button>
          </div>
          {flagged.length === 0 ? (
            <p className="mt-6 text-center text-xs text-slate-500 dark:text-slate-400">
              No flagged claims right now.
            </p>
          ) : (
            <div className="mt-4 divide-y divide-slate-100 dark:divide-slate-800">
              {flagged.map((c) => (
                <button
                  key={c.claim_id}
                  onClick={() => onOpenClaim(c.claim_id)}
                  className="flex w-full items-center justify-between gap-3 py-3 text-left transition hover:bg-slate-50 rounded-lg px-2 dark:hover:bg-slate-800/50"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold text-slate-900 dark:text-white">{c.claim_id}</span>
                      <span className="text-xs text-slate-500 dark:text-slate-400">
                        {c.result?.fields?.patient_name}
                      </span>
                    </div>
                    <div className="mt-0.5 text-xs text-rose-600 dark:text-rose-400">
                      {c.result?.fraud_flags?.join(' · ')}
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="text-sm font-bold tabular-nums text-slate-900 dark:text-white">
                      {INR(c.result?.payable_amount)}
                    </div>
                    <div className="text-[11px] text-teal-600 dark:text-teal-400">Review →</div>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="grid gap-3 lg:col-span-5">
          {[
            {
              icon: Lock,
              title: 'India Data Residency Ready',
              desc: 'Deployable on AWS ap-south-1 (Mumbai) or on-prem Docker Compose so PHI stays inside India.',
            },
            {
              icon: CheckCircle2,
              title: 'Zero LLM Rupee Math',
              desc: 'Every deduction is computed by deterministic Python + declarative policies.json for instant M7 updates.',
            },
            {
              icon: Clock,
              title: '4 Days → Under 4 Hours',
              desc: 'Automated document prep, clause citations, and parallel SOAP policy lookup cut officer review time.',
            },
            {
              icon: Activity,
              title: 'Full Auditability',
              desc: 'Every extraction, rule execution, SOAP retry, and human override is persisted in an append-only trail.',
            },
          ].map((feat) => (
            <div
              key={feat.title}
              className="flex items-start gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-[#0c1a2a]"
            >
              <div className="rounded-lg bg-teal-50 p-2 text-teal-600 dark:bg-teal-950/60 dark:text-teal-400">
                <feat.icon className="h-4 w-4" />
              </div>
              <div>
                <h4 className="text-xs font-bold text-slate-900 dark:text-white">{feat.title}</h4>
                <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">{feat.desc}</p>
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
