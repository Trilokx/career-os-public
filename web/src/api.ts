export type Stage =
  | 'interested' | 'preparing' | 'ready' | 'submitted' | 'in_process'
  | 'offer' | 'accepted' | 'rejected' | 'withdrawn' | 'closed'

export type Triage = 'new' | 'saved' | 'skipped' | 'dismissed'

export type Signals = {
  commute_minutes?: number
  office_requirement?: string
  work_location_fit?: string
  employer_geo?: string
  salary_min?: number
  salary_max?: number
  salary_month?: [number | null, number | null]
  work_mode?: 'remote' | 'hybrid' | 'office'
  remote_type?: string
  ai_route?: string
  reasons?: string[]
  // Mission fit (radar src/pipeline/mission.py): 0-100, route to the target region, role family, why and what is missing.
  mission_score?: number
  mission_route?: MissionRoute
  mission_family?: string | null
  mission_reasons?: string[]
  mission_gaps?: string[]
  training?: boolean
}

export type MissionRoute = 'anywhere' | 'region_remote' | 'emea' | 'asia' | 'region_onsite' | 'remote_unclear' | 'europe_contract'

/** Short labels for the route to the target region, strongest first. */
export const ROUTE_LABEL: Record<MissionRoute, string> = {
  anywhere: 'Wereldwijd remote', region_remote: 'Remote · doelregio', emea: 'Remote · EMEA', asia: 'Remote · Azië',
  region_onsite: 'Doelregio op locatie', remote_unclear: 'Remote · land onbekend', europe_contract: 'Remote · EU (contractor)',
}
export const ROUTE_ORDER: MissionRoute[] = ['anywhere', 'region_remote', 'emea', 'asia', 'region_onsite', 'remote_unclear', 'europe_contract']
export const ROUTE_TONE: Record<MissionRoute, 'positive' | 'accent' | 'caution' | 'neutral'> = {
  anywhere: 'positive', region_remote: 'positive', emea: 'accent', asia: 'accent', region_onsite: 'accent', remote_unclear: 'caution', europe_contract: 'caution',
}
/** Score parts and their maximum, in the order the radar adds them up. */
export const MISSION_PARTS: { key: string; label: string; max: number }[] = [
  { key: 'route', label: 'Werkbaar vanuit de doelregio', max: 40 }, { key: 'role', label: 'Rol past', max: 25 },
  { key: 'level', label: 'Niveau', max: 15 }, { key: 'salary', label: 'Salaris', max: 10 }, { key: 'training', label: 'Opleiding', max: 10 },
]

export type ScreeningAnswer = { question: string; answer: string; basis: string; needs_confirmation: boolean }
export type SheetField = { field: string; value: string }
export type PackageResult = {
  cv: Doc; answers: Doc; letter?: Doc; sheet: SheetField[]; screening: ScreeningAnswer[]
  keywords_covered: string[]; gaps: string[]; cost_usd: number
}

export type Item = {
  first_seen_at?: string | null
  id: string
  organization_id?: string | null
  has_logo?: boolean
  title: string
  company: string
  location: string
  url: string | null
  track: string | null
  radar_score: number | null
  radar_result: string | null
  triage: Triage
  source: string
  liveness: 'open' | 'closed' | 'unknown' | null
  verified_at: string | null
  signals: Signals
  last_seen_at: string | null
  closes_at: string | null
  application_id: string | null
  stage: Stage | null
  verdict: 'apply' | 'stretch' | 'skip' | null
  fit_score: number | null
  fit_summary: string | null
}

export type Requirement = { requirement: string; essential: boolean; status: 'met' | 'partial' | 'missing' | 'unclear'; evidence: string }
export type FitReport = {
  verdict: 'apply' | 'stretch' | 'skip'; fit_score: number; summary: string; requirements: Requirement[]
  strengths: string[]; risks: string[]; level_fit: string; work_mode: string; salary_note: string; check_before_applying: string[]
  about_role?: string[]; offer?: string[]
}

export type Event = { id: number; occurred_at: string; kind: string; actor: string; summary: string; data?: { from?: Stage; to?: Stage; note?: string | null } }

export type Detail = {
  opportunity: Item & { description: string; apply_url: string | null; source: string; raw: Record<string, unknown>; posted_at: string | null }
  application: { id: string; stage: Stage; submitted_at: string | null; next_action: string | null; notes: string } | null
  events: Event[]
  assessments: { id: string; created_at: string; verdict: string; fit_score: number; summary: string; report: FitReport }[]
  documents: Doc[]
}

export type Doc = {
  id: string; kind: string; title: string; status: 'draft' | 'approved' | 'sent' | 'archived'; version: number; external_url: string | null
  updated_at: string; content: string; notes: string[]; source: string; model: string | null
}

export type Today = {
  focus: { kind: 'ready' | 'prepare' | 'follow_up' | 'pick'; item: Item & { submitted_at?: string | null } } | null
  picks: Item[]; more: number
  todo: Item[]; follow_up: Sent[]; silent: Sent[]
  pipeline: { ready: number; preparing: number; active: number; offers: number; rejected: number }
  inbox: { occurred_at: string; kind: string; summary: string; opportunity_id: string | null; title: string | null; company: string | null }[]
  last_scan: { at: string; status: string } | null
}

export type Sent = Item & { submitted_at: string | null }

export type MailItem = {
  id: string; received_at: string; sender: string; subject: string; summary: string; classification: string | null; status: string
  suggested_stage: Stage | null; from_stage: Stage | null; stage: Stage | null; opportunity_id: string | null; title: string | null
  company: string | null; organization_id: string | null; has_logo: boolean
}

export type MailStatus = {
  connected: boolean; client_file: boolean; counts: Record<string, number>
  last_scan: { started_at: string; status: string } | null
}

export type Health = {
  database: string; opportunities: number
  last_scan: { at: string; status: string } | null
  checks: { level: 'red' | 'amber'; check: string; detail: string }[]
}

export type Insights = {
  totals: { submitted: number; responses: number; interviews: number; offers: number; rejections: number; waiting: number; median_days_to_response: number | null }
  weeks: { week: string; assessed: number; saved: number; submitted: number; responses: number }[]
  per_track: { track: string; assessed: number; apply: number; stretch: number; skip: number; avg_fit: string | null; submitted: number; responded: number; interviews: number }[]
  per_source: { source: string; candidates: number; kept: number; applied: number }[]
  goal: { target: number; this_week: number }
  stages: Partial<Record<Stage, number>>
}

export type ProfileHeader = { name?: string; now: string; education: string; next: string; pitch: string }

export type AISettings = {
  model: string | null; auto: 'board' | 'selection' | 'off'; route: string | null
  options: { id: string; label: string; note: string }[]
}

export type Profile = {
  header: ProfileHeader | null
  cv: { label: string; url: string; language: string; updated_at: string | null }[]
  writing_sample: string
  story: string
  evidence: { id: string; kind: string; title: string; summary: string; skills: string[]; url: string | null; verified: boolean }[]
  goals: { id: string; title: string; status: string; target: string; due_date: string | null; progress: number | null }[]
  documents: { id: string; kind: string; title: string; status: string; external_url: string | null; company: string | null; opportunity_id: string | null
    updated_at: string; source: string; organization_id: string | null; has_logo: boolean }[]
  criteria: { version: number; created_at: string; note: string; actor: string; config: Record<string, any> } | null
  criteria_history: { version: number; created_at: string; note: string; actor: string }[]
}

export type System = {
  runs: { job: string; started_at: string; finished_at: string | null; status: string; error: string | null }[]
  ai: { configured: boolean; model: string; month_spend_usd: number; budget_usd: number }
}

export async function get<T>(path: string): Promise<T> {
  const r = await fetch(`/api/${path}`)
  if (!r.ok) throw new Error(`${r.status}`)
  return r.json()
}

export async function post<T>(path: string, body: unknown = {}): Promise<T> {
  const r = await fetch(`/api/${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-COS': '1' },
    body: JSON.stringify(body),
  })
  if (!r.ok) {
    const detail = await r.json().catch(() => ({}))
    throw new Error(detail.detail || detail.error || `${r.status}`)
  }
  return r.json()
}

export const STAGE_LABEL: Record<Stage, string> = {
  interested: 'Interesse', preparing: 'Voorbereiden', ready: 'Klaar', submitted: 'Verstuurd', in_process: 'In gesprek',
  offer: 'Aanbod', accepted: 'Aangenomen', rejected: 'Afgewezen', withdrawn: 'Ingetrokken', closed: 'Gesloten',
}

/** Stage changes are stored as "ready → submitted"; show them in words. */
export function eventLabel(e: Event): string {
  if ((e.kind === 'stage_changed' || e.kind === 'mail') && e.data?.to) return `${STAGE_LABEL[e.data.to]}${e.data.note ? ` · ${e.data.note}` : ''}`
  return e.summary
}

export const NEXT_STAGES: Record<Stage, Stage[]> = {
  interested: ['preparing', 'withdrawn'], preparing: ['ready', 'withdrawn'], ready: ['submitted', 'preparing'],
  submitted: ['in_process', 'rejected', 'withdrawn'], in_process: ['offer', 'rejected', 'withdrawn'],
  offer: ['accepted', 'rejected', 'withdrawn'], accepted: [], rejected: [], withdrawn: ['interested'], closed: ['interested'],
}

export const STAGE_ACTION: Partial<Record<Stage, string>> = {
  preparing: 'Voorbereiden', ready: 'Klaar om te versturen', submitted: 'Ik heb hem verstuurd', in_process: 'Uitnodiging ontvangen',
  offer: 'Aanbod ontvangen', accepted: 'Aangenomen', rejected: 'Afgewezen', withdrawn: 'Intrekken', interested: 'Heropenen',
}

export const TRACK_LABEL: Record<string, string> = {
  public_sector_digital_process: 'Overheid', digital_process_business_ops: 'Proces', tech_implementation: 'Tech',
  commercial_b2b: 'Commercieel', unknown: 'Overig',
}

/** Same-origin URL of the employer logo the Mac fetched, if any. */
export function logoUrl(item: { organization_id?: string | null; has_logo?: boolean }): string | null {
  return item.has_logo && item.organization_id ? `/api/logos/${item.organization_id}` : null
}

export const TRACK_ORDER = ['public_sector_digital_process', 'digital_process_business_ops', 'tech_implementation', 'commercial_b2b'] as const
export const TRACK_COLOR: Record<string, string> = {
  public_sector_digital_process: '#0f766e', digital_process_business_ops: '#4338ca', tech_implementation: '#7c3aed', commercial_b2b: '#c2410c', unknown: '#a8a29e',
}

export const VERDICT_LABEL = { apply: 'Solliciteren', stretch: 'Stretch', skip: 'Overslaan' } as const

export function officeLabel(value?: string): string | null {
  return ({
    fully_remote: 'Remote', optional_office: 'Kantoor optioneel', '<=1_day_week': '≤ 1 dag kantoor',
    '2_days_week': '2 dagen kantoor', '3_days_week': '3 dagen kantoor', '3plus_days_week': '4+ dagen kantoor',
    fully_onsite: 'Op locatie',
  } as Record<string, string>)[value ?? ''] ?? null
}

export function relative(iso: string | null | undefined): string {
  if (!iso) return '—'
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000)
  if (minutes < 1) return 'zojuist'
  if (minutes < 60) return `${minutes} min geleden`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours} uur geleden`
  const days = Math.round(hours / 24)
  return days === 1 ? 'gisteren' : `${days} dagen geleden`
}

export function shortDate(iso: string | null | undefined): string {
  return iso ? new Date(iso).toLocaleDateString('nl-NL', { day: 'numeric', month: 'short' }) : '—'
}

export function salaryLabel(s?: Signals): string | null {
  const [lo, hi] = s?.salary_month ?? []
  const k = (n: number) => (n / 1000).toLocaleString('nl-NL', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
  if (lo && hi) return `€ ${k(lo)}–${k(hi)}k`
  if (lo || hi) return `€ ${k((lo || hi)!)}k`
  return null
}

/** Remote without a residence requirement, so it can be done from abroad (e.g. a target region abroad). */
export function anywhereRemote(s?: Signals): boolean {
  return s?.work_location_fit === 'remote_global_confirmed' || s?.remote_type === 'worldwide'
}

export function workLabel(s?: Signals): string | null {
  if (s?.work_mode === 'remote' || s?.office_requirement === 'fully_remote') return 'Remote'
  return officeLabel(s?.office_requirement) ?? (s?.work_mode === 'hybrid' ? 'Hybride' : null)
}

export function daysUntil(iso: string | null | undefined): number | null {
  if (!iso) return null
  return Math.ceil((new Date(iso).getTime() - Date.now()) / 86_400_000)
}

export function daysSince(iso: string | null | undefined): number | null {
  if (!iso) return null
  return Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000)
}

/** 0-100: the AI fit score when present, else the radar's own ranking mapped onto the same scale. */
export function matchPercent(item: Pick<Item, 'fit_score' | 'radar_score'>): number | null {
  if (item.fit_score) return item.fit_score * 20
  if (item.radar_score == null) return null
  const score = Number(item.radar_score)
  // Mission scores are already 0-100; older radar scores (about 0-6) are mapped onto that scale.
  if (score > 10) return Math.round(score)
  return Math.max(10, Math.min(99, Math.round((score / 5.5) * 100)))
}

/**
 * A short place for under a title. Imported applications carry whole notes in their location field
 * ("Remote Europe; current recruiting material describes..."); keep the first clause, then tame remote phrasing.
 */
export function placeLabel(location: string | null | undefined): string {
  if (!location) return ''
  let place = location.split(/;|\. | – | — | \(/)[0].split(',')[0].trim()
  if (/remote|anywhere|work from/i.test(place) && place.length > 22) {
    const region = place.match(/\b(Europe|EU|EMEA|Netherlands|Nederland|Global|Worldwide|the World)\b/i)?.[1]
    place = region ? `Remote · ${/the world|worldwide/i.test(region) ? 'wereldwijd' : region}` : 'Remote'
  }
  return place.length > 32 ? `${place.slice(0, 30).trim()}…` : place
}

export function companyName(name: string): string {
  return name && name === name.toLowerCase() ? name.replace(/(^|[\s-])\p{L}/gu, (c) => c.toUpperCase()) : name
}
