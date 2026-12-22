export type DecisionType = 'approve' | 'partial' | 'reject' | 'query'
export type ClaimStatus = 'queued' | 'processing' | 'ready' | 'failed'

export interface LineAdjudication {
  description: string
  category: string
  billed_amount: number
  deducted_amount: number
  payable_amount: number
  reason: string
  clause?: string | null
  file_name: string
  page_index: number
}

export interface FraudDetail {
  flag: string
  severity: 'high' | 'medium' | 'low'
  clause: string
  message: string
  evidence: Record<string, unknown>
}

export interface ExtractedPage {
  file_name: string
  page_index: number
  page_type: string
  confidence: number
  patient_name?: string | null
  age?: number | null
  admission_date?: string | null
  discharge_date?: string | null
  bill_date?: string | null
  bill_number?: string | null
  hospital_name?: string | null
  diagnosis?: string | null
  declared_total?: number | null
  raw_text: string
  language: string
  is_handwritten: boolean
}

export interface PolicyInfo {
  policy_number: string
  plan: string
  member_name: string
  age: number
  gender: string
  date_of_birth: string
  sum_insured: number
  first_policy_start_date: string
}

export interface ClaimFields {
  patient_name?: string | null
  admission_date?: string | null
  discharge_date?: string | null
  diagnosis?: string | null
  total_billed: number
  policy_number?: string | null
  hospital_name?: string | null
  age?: number | null
  room_rate_per_day?: number | null
  room_days?: number | null
  is_icu?: boolean
  is_accident?: boolean
}

export interface AdjudicationResult {
  decision: DecisionType
  payable_amount: number
  total_billed: number
  non_payable_deduction: number
  proportionate_deduction: number
  room_rent_limit_per_day?: number | null
  room_rent_ratio: number
  sub_limit_deduction: number
  copay_deduction: number
  copay_percent: number
  waiting_period_violation: boolean
  sum_insured_cap_deduction: number
  reason: string
  policy_clauses: string[]
  line_items: LineAdjudication[]
  clause_reasoning: string
  fraud_flags: string[]
  fraud_details: FraudDetail[]
  fields: ClaimFields
  field_sources: Record<string, { file_name: string; page_index: number; page_type: string }>
  cost_inr_estimate: number
  latency_ms: Record<string, number>
}

export interface AuditLog {
  id: number
  claim_id?: string | null
  actor: string
  action: string
  details: Record<string, unknown>
  created_at: string
}

export interface ClaimRecord {
  claim_id: string
  policy_number: string
  status: ClaimStatus
  progress: number
  stage: string
  network: boolean
  source: string
  files: string[]
  pages: ExtractedPage[]
  policy: PolicyInfo | null
  result: AdjudicationResult | null
  final_decision?: DecisionType | null
  final_payable_amount?: number | null
  override_reason?: string | null
  reviewed_by?: string | null
  reviewed_at?: string | null
  soap_reference_number?: string | null
  soap_status?: string | null
  soap_request_id?: string | null
  error?: string | null
  attempts: number
  cost_inr_estimate: number
  processing_ms: number
  created_at: string
  updated_at: string
  audit_logs?: AuditLog[]
}

export interface Metrics {
  total_claims: number
  by_status: Record<string, number>
  by_decision: Record<string, number>
  flagged_claims: number
  reviewed_claims: number
  soap_synced_claims: number
  avg_processing_ms: number
  avg_cost_inr_estimate: number
  baseline_turnaround_days: number
  target_turnaround_hours: number
  soap: {
    endpoint: string
    has_active_token: boolean
    token_age_seconds: number | null
    calls_on_token: number
    max_calls: number
    total_logins: number
    total_calls: number
    total_retries: number
    last_error: string | null
  }
}
