/** 样本检测转交专用接口封装：箱签收、样本交接、检测归属回执、核验与放归闸门。 */
import { request } from './client'

export interface TransferResult<T = Record<string, unknown>> {
  ok: boolean
  message: string
  code?: string | null
  payload?: T | null
}

export interface ChainEvent {
  at: string
  type: string
  actor: string
  text: string
  [key: string]: unknown
}

export interface ColdBox {
  id: string
  code: string
  name: string
  temperature: string
  box_seal_no: string
  transporter: string
  carrier: string
  arrived_at: string
  signed: boolean
  signed_by_group: string | null
  signed_by_person: string
  signed_at: string
  received_from: string
  custodian_group: string | null
  status: string
  note: string
  sample_codes: string[]
  chain: ChainEvent[]
}

export interface HandoverOrder {
  id: string
  sample_code: string
  box_id: string
  box_code: string
  individual: string
  from_point: string
  from_clerk: string
  handover_mode: string
  signed_sample_no: string
  signed_at: string
  to_group: string
  to_bench: string
  status: string
  status_note: string
  receipt_no: string | null
  receipt_at: string | null
  receipt_person: string | null
  returned_at: string | null
  return_person: string | null
  return_reason: string | null
  closed_at: string | null
  route_note: string
  chain: ChainEvent[]
}

export interface ClaimRecord {
  id: string
  sample_code: string
  group: string
  person: string
  via: string
  at: string
  status: string
  conflict_id?: string
  note?: string
  released_at?: string
}

export interface ConflictRecord {
  id: string
  sample_code: string
  raised_at: string
  type: string
  description: string
  active_handover_id: string
  active_handover_to_group: string
  claim_id: string
  claim_group: string
  status: string
  resolution: string | null
  resolved_at: string | null
}

export interface OwnershipReceipt {
  id: string
  no: string
  kind: string
  sample_code: string
  individual: string
  rescue_id: number | null
  box_id: string
  box_code: string
  group: string
  group_name: string
  bench: string
  handover_id: string
  received_at: string
  receiver: string
  via: string
  route_note: string
  note?: string
}

export interface TestResultRecord {
  id: string
  no: string
  sample_code: string
  group: string
  group_name: string
  bench: string
  method: string
  conclusion: string
  verdict: string
  summary: string
  operator: string
  submitted_at: string
  purpose: string
  rescue_id: number | null
  verification_id: string | null
}

export interface VerificationRecord {
  id: string
  no: string
  sample_code: string
  individual: string
  rescue_id: number | null
  group: string
  group_name: string
  bench: string
  receipt_id: string
  result_id: string | null
  conclusion: string
  summary: string
  operator: string
  issued_at: string
  purpose: string
}

export interface SealSupplement {
  id: string
  no: string
  sample_code: string
  old_seal_no: string
  new_seal_no: string
  evidence: string
  operator: string
  at: string
  status: string
}

export interface TransferSample {
  id: number
  code: string
  genetic_sample_id: number | null
  box_id: string
  box_code: string
  individual: string
  rescue_id: number | null
  individual_species: string
  sample_type: string
  tube_no: string
  seal_no: string
  seal_status: string
  seal_evidence: string
  collected_at: string
  collector: string
  purpose: string
  release_check: boolean
  state: string
  state_note: string
  owner_group: string | null
  owner_receipt_id: string | null
  owner_confirmed_at: string | null
  active_handover_id: string | null
  identity_confirmed: boolean
  identity_confirmed_at: string | null
  verification_id: string | null
  result_id: string | null
  chain: ChainEvent[]
  box?: ColdBox
  handovers: HandoverOrder[]
  claims: ClaimRecord[]
  conflicts: ConflictRecord[]
  receipts: OwnershipReceipt[]
  results: TestResultRecord[]
  verifications: VerificationRecord[]
  supplements: SealSupplement[]
}

export interface EligibilityGroup {
  group: string
  name: string
  bench: string
  pending_confirm: string[]
  received: string[]
  claimable: string[]
  conflict_claims: { claim_id: string; sample_code: string; conflict_id?: string }[]
}

export interface TransferState {
  schema: string
  scenario_date: string
  groups: { code: string; name: string; bench: string; leader: string }[]
  desks: { code: string; name: string; clerk?: string; staff?: string }[]
  boxes: ColdBox[]
  samples: TransferSample[]
  handovers: HandoverOrder[]
  claims: ClaimRecord[]
  conflicts: ConflictRecord[]
  receipts: OwnershipReceipt[]
  results: TestResultRecord[]
  verifications: VerificationRecord[]
  supplements: SealSupplement[]
  release_receipts: Record<string, unknown>[]
  seq: Record<string, number>
  eligibility: Record<'A' | 'B', EligibilityGroup>
}

export interface GateTarget {
  sample_code: string
  individual: string
  purpose: string
  release_check: boolean
  state: string
  seal_status: string
  owner_group: string | null
  owner_name: string | null
  owner_bench: string | null
  receipt: OwnershipReceipt | null
  result: TestResultRecord | null
  verification: VerificationRecord | null
  identity_confirmed: boolean
  satisfied: boolean
}

export interface ReleaseBoardRow {
  rescue_id: number
  救护对象: string
  status: string
  康复状态: string
  救护人: string
  rehab_ready: boolean
  can_release: boolean | null
  reasons: string[]
  targets: GateTarget[]
  release_receipt?: ReleaseReceipt | null
}

export interface ReleaseReceipt {
  回执编号: string
  回执类型: string
  救护记录ID: number
  救护对象: string
  值班医生: string
  放归时间: string
  放归地点: string
  本次核验样本: string
  样本归属救护个体: string
  实际检测归属组: string
  实际检测台: string
  检测归属回执号: string | null
  接收时间: string | null
  检测结果编号: string | null
  检测结论: string | null
  核验单编号: string | null
  核验结论: string | null
  核验说明: string
  箱签收留存: string
  链路说明: string
}

export interface IndividualTrace {
  individual: string
  samples: TransferSample[]
  final_receiver: {
    sample_code: string
    individual: string
    owner_group: string
    owner_name: string
    owner_bench: string
    receipt: OwnershipReceipt | null
    verification: VerificationRecord | null
    result: TestResultRecord | null
  } | null
}

async function getJson<T>(path: string): Promise<T> {
  const response = await request(path)
  if (!response.ok) {
    let detail = `接口返回 ${response.status}`
    try {
      const body = await response.json()
      detail = body.detail || body.message || detail
    } catch {
      /* ignore */
    }
    throw new Error(detail)
  }
  return (await response.json()) as T
}

async function postAction<T = Record<string, unknown>>(
  path: string,
  body: Record<string, unknown> = {},
): Promise<TransferResult<T>> {
  const response = await request(path, {
    method: 'POST',
    body: JSON.stringify(body),
  })
  const data = (await response.json().catch(() => ({}))) as TransferResult<T>
  if (!response.ok && !data.message) {
    throw new Error(`接口返回 ${response.status}`)
  }
  return data
}

const samplePath = (code: string, suffix: string) =>
  `/api/sample-transfer/samples/${encodeURIComponent(code)}/${suffix}`

export const transferApi = {
  state: () => getJson<TransferState>('/api/sample-transfer/state'),
  reset: () => postAction('/api/sample-transfer/reset'),
  releaseBoard: () => getJson<{ items: ReleaseBoardRow[]; total: number }>('/api/sample-transfer/release-board'),
  trace: (individual: string) =>
    getJson<IndividualTrace>(`/api/sample-transfer/trace?individual=${encodeURIComponent(individual)}`),
  duplicateCheck: (group: 'A' | 'B', boxId?: string) =>
    getJson<{
      ok: boolean
      group: string
      group_name: string
      items: { code: string; box_id: string; claimable: boolean; reasons: string[]; owner_group: string | null }[]
      duplicates: { code: string; owner_group: string; owner_name: string; box_id: string }[]
    }>(`/api/sample-transfer/duplicate-check?group=${group}${boxId ? `&box_id=${encodeURIComponent(boxId)}` : ''}`),
  claim: (code: string, group: 'A' | 'B', person = '', note = '') =>
    postAction(samplePath(code, 'claims'), { group, person, note }),
  confirmHandover: (hoId: string, group: 'A' | 'B' | '', person = '') =>
    postAction(`/api/sample-transfer/handovers/${encodeURIComponent(hoId)}/confirm`, { group, person }),
  returnHandover: (hoId: string, reason: string, person = '', group: 'A' | 'B' | '' = '') =>
    postAction(`/api/sample-transfer/handovers/${encodeURIComponent(hoId)}/return`, { reason, person, group }),
  submitResult: (code: string, body: Record<string, unknown>) =>
    postAction<{ result: TestResultRecord; sample: TransferSample }>(samplePath(code, 'results'), body),
  supplementSeal: (code: string, newSealNo: string, evidence: string, operator = '') =>
    postAction<{ supplement: SealSupplement }>(samplePath(code, 'seal-supplements'), {
      new_seal_no: newSealNo, evidence, operator,
    }),
  recheckSeal: (code: string, passed: boolean, note = '', operator = '') =>
    postAction(samplePath(code, 'seal-recheck'), { passed, note, operator }),
  confirmIdentity: (code: string, individual: string, operator = '') =>
    postAction(samplePath(code, 'identity-confirm'), { individual, operator, match: true }),
  issueVerdict: (code: string, body: Record<string, unknown>) =>
    postAction<{ verification: VerificationRecord }>(samplePath(code, 'verdicts'), body),
}
