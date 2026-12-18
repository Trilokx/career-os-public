import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import {
  ArrowUpRight, Briefcase, Building2, Check, ChevronDown, CircleAlert, Globe, GraduationCap, House, Laptop, MapPin, Pencil, Plane, Plus,
  Sparkles, Target, X,
} from 'lucide-react'
import {
  companyName, get, logoUrl, post, relative, shortDate, TRACK_COLOR, TRACK_LABEL, TRACK_ORDER,
  type AISettings, type Health, type Profile as Data, type ProfileHeader, type System,
} from '../api'
import { Button, Card, Empty, Monogram, Page, Pill, PillTabs, Section, Segmented, Skeleton } from '../ui'
import { go } from '../router'
import { GmailCard } from './Mail'
import { setTheme, useTheme, type Theme } from '../theme'

const TABS = [
  { id: 'profiel', label: 'Profiel' }, { id: 'zoekprofiel', label: 'Zoekprofiel' }, { id: 'documenten', label: 'Documenten' },
  { id: 'groei', label: 'Groei' }, { id: 'systeem', label: 'Systeem' },
]
const KIND: Record<string, string> = { paid_experience: 'Werkervaring', project: 'Project', qualification: 'Kwalificatie', result: 'Resultaat', education: 'Opleiding' }
const PRIORITY = [{ value: 0, label: 'Geen' }, { value: 0.1, label: 'Laag' }, { value: 0.25, label: 'Normaal' }, { value: 0.4, label: 'Hoog' }]
const nearest = (w: number) => PRIORITY.reduce((a, b) => (Math.abs(b.value - w) < Math.abs(a.value - w) ? b : a)).value
const euro = (n: number) => `€ ${Math.round(n).toLocaleString('nl-NL')}`

export default function Profile({ tab }: { tab: string }) {
  const data = useQuery({ queryKey: ['profile'], queryFn: () => get<Data>('profile') })
  const d = data.data
  return (
    <Page eyebrow="Wie je bent en wat je zoekt" title="Dossier">
      <div className="no-scrollbar -mx-5 mb-7 overflow-x-auto px-5 md:mx-0 md:px-0">
        <PillTabs className="w-max" value={tab} onChange={(t) => go(`/dossier/${t}`)} options={TABS.map((t) => ({ value: t.id, label: t.label }))} />
      </div>
      {tab === 'systeem' ? <SystemPanel /> : !d ? <Skeleton rows={3} tall /> : (
        tab === 'zoekprofiel' ? <SearchProfile data={d} /> :
        tab === 'documenten' ? <Documents data={d} /> :
        tab === 'groei' ? <Growth data={d} /> :
        <Overview data={d} />
      )}
    </Page>
  )
}

/* ---------- Profiel ---------- */

function Overview({ data }: { data: Data }) {
  const [editing, setEditing] = useState(false)
  const tracks = data.criteria?.config.career_tracks ?? {}
  const mix = TRACK_ORDER.map((t) => ({ track: t, weight: Number(tracks[t]?.weight ?? 0) })).filter((x) => x.weight > 0)
  const total = mix.reduce((s, x) => s + x.weight, 0) || 1
  const h = data.header

  return (
    <>
      {/* Who you are and where you are heading, with the direction mix: one card, full width. */}
      {editing ? <HeaderForm header={h} done={() => setEditing(false)} /> : (
        <div className="relative overflow-hidden rounded-[24px] p-5 text-white shadow-lift md:p-7"
             style={{ background: 'linear-gradient(140deg, #0c0a09 0%, #1c1917 45%, #3730a3 130%)' }}>
          <div className="pointer-events-none absolute -right-20 -top-24 size-64 rounded-full bg-indigo-500/20 blur-3xl" />
          <div className="relative">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                {h?.name && <p className="text-[13px] font-medium text-white/60">{h.name}</p>}
                <p className="mt-1 text-[19px] font-semibold leading-snug tracking-tight md:text-[22px]">{h?.pitch || 'Vertel in één zin wie je bent.'}</p>
              </div>
              <button onClick={() => setEditing(true)} aria-label="Bewerken"
                      className="grid size-9 shrink-0 place-items-center rounded-full bg-white/10 text-white/80 transition hover:bg-white/20 hover:text-white active:scale-95"><Pencil size={15} /></button>
            </div>
            <div className="mt-5 grid gap-3 md:grid-cols-3">
              <HeroLine icon={<Briefcase size={16} />} label="Nu">{h?.now}</HeroLine>
              <HeroLine icon={<GraduationCap size={16} />} label="Opleiding">{h?.education}</HeroLine>
              <HeroLine icon={<Target size={16} />} label="Volgende stap">{h?.next}</HeroLine>
            </div>
            <button onClick={() => go('/dossier/zoekprofiel')} className="group mt-6 block w-full text-left">
              <span className="flex items-center justify-between text-[12px] text-white/60">
                <span>Richtingmix</span>
                <span className="flex items-center gap-1 transition group-hover:text-white">Aanpassen<ArrowUpRight size={12} /></span>
              </span>
              <span className="mt-2 flex h-2.5 gap-1 overflow-hidden rounded-full">
                {mix.map((x) => <span key={x.track} className="transition-all duration-500" style={{ width: `${(x.weight / total) * 100}%`, background: TRACK_COLOR[x.track] }} />)}
              </span>
              <span className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1.5">
                {mix.map((x) => (
                  <span key={x.track} className="flex items-center gap-1.5 text-[12px] text-white/80">
                    <span className="size-2 rounded-full" style={{ background: TRACK_COLOR[x.track] }} />
                    {TRACK_LABEL[x.track]} <span className="tabular-nums text-white/50">{Math.round((x.weight / total) * 100)}%</span>
                  </span>
                ))}
              </span>
            </button>
          </div>
        </div>
      )}

      <div className="mt-9 lg:grid lg:grid-cols-2 lg:items-start lg:gap-x-8 lg:[&>section]:mt-0">
        {data.cv.length > 0 && (
          <Section title="CV's" action={<span className="text-[13px] text-ink-3">{data.cv.length} versies</span>}>
            <CvList cv={data.cv} />
          </Section>
        )}
        <TextSetting text={data.writing_sample} title="Jouw schrijfstijl" endpoint="settings/writing-sample" icon={<Pencil size={16} />}
                     emptyLabel="Voeg een schrijfvoorbeeld toe" setLabel="Schrijfvoorbeeld ingesteld"
                     hint="Een tekst die je zelf schreef (mail, brief). Brieven nemen de toon en zinslengte over, niet de inhoud."
                     placeholder="Plak hier een eigen tekst van een paar alinea's" />
      </div>

      <TextSetting text={data.story} title="Mijn verhaal" endpoint="settings/story" icon={<Sparkles size={16} />}
                   emptyLabel="Vertel waarom je deze stap zet" setLabel="Je verhaal staat erin" rows={10}
                   hint="Wat je drijft, waarom deze overstap en waar je naartoe wilt. Beoordelingen en brieven bouwen hierop voort."
                   placeholder="In je eigen woorden: hoe je interesse ontstond, wat je al doet en wat je zoekt" />

      <Evidence items={data.evidence} />
    </>
  )
}

export function CvList({ cv }: { cv: Data['cv'] }) {
  return (
    <Card className="divide-y divide-line overflow-hidden">
      {cv.map((c) => (
        <a key={c.url} href={c.url} target="_blank" rel="noreferrer noopener" className="group hoverable-row flex items-center gap-4 px-4 py-3.5">
          <span className="grid size-10 shrink-0 place-items-center rounded-[12px] bg-accent-soft text-[12px] font-bold uppercase text-accent">{c.language || 'cv'}</span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-[15px] font-medium">{c.label.replace(/\.pdf$/i, '')}</span>
            <span className="block text-[12px] text-ink-3">{c.updated_at ? shortDate(c.updated_at) : 'Google Drive'}</span>
          </span>
          <ArrowUpRight size={16} className="shrink-0 text-ink-3 transition group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-ink" />
        </a>
      ))}
    </Card>
  )
}

/** A free text kept in settings: your story (what drives you) or a writing sample (how you write). */
function TextSetting({ text, title, endpoint, icon, emptyLabel, setLabel, hint, placeholder, rows = 8 }: {
  text: string; title: string; endpoint: string; icon: ReactNode; emptyLabel: string; setLabel: string; hint: string; placeholder: string; rows?: number
}) {
  const qc = useQueryClient()
  const [value, setValue] = useState(text)
  const [open, setOpen] = useState(false)
  useEffect(() => setValue(text), [text])
  const save = useMutation({ mutationFn: () => post(endpoint, { content: value }), onSuccess: () => qc.invalidateQueries({ queryKey: ['profile'] }) })
  return (
    <Section title={title}>
      <Card className="p-4">
        <button onClick={() => setOpen(!open)} className="group flex w-full items-start gap-3 text-left">
          <span className="grid size-10 shrink-0 place-items-center rounded-full bg-accent-soft text-accent">{icon}</span>
          <span className="min-w-0 flex-1">
            <span className="block text-[15px] font-semibold">{text ? setLabel : emptyLabel}</span>
            <span className="block text-[13px] leading-snug text-ink-3">{hint}</span>
          </span>
          <ChevronDown size={18} className={clsx('mt-2 text-ink-3 transition-transform', open && 'rotate-180')} />
        </button>
        {open && (
          <div className="mt-3">
            <textarea rows={rows} value={value} onChange={(e) => setValue(e.target.value)} placeholder={placeholder}
                      className="w-full resize-y rounded-control bg-subtle px-3 py-2.5 text-[14px] leading-relaxed outline-none focus:ring-2 focus:ring-accent/40" />
            <div className="mt-2 flex items-center gap-3">
              <Button onClick={() => save.mutate()} disabled={save.isPending || value === text}>Opslaan</Button>
              {save.isSuccess && value === text && <span className="flex items-center gap-1 text-[13px] text-positive"><Check size={14} />Opgeslagen</span>}
            </div>
          </div>
        )}
      </Card>
    </Section>
  )
}

function HeroLine({ icon, label, children }: { icon: ReactNode; label: string; children: ReactNode }) {
  return (
    <div className="flex gap-3">
      <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-white/10 text-white/80">{icon}</span>
      <div className="min-w-0"><p className="text-[12px] text-white/50">{label}</p><p className="text-[14px] leading-snug text-white/90">{children || '—'}</p></div>
    </div>
  )
}

function HeaderForm({ header, done }: { header: ProfileHeader | null; done: () => void }) {
  const qc = useQueryClient()
  const [form, setForm] = useState<ProfileHeader>({ name: '', now: '', education: '', next: '', pitch: '', ...header })
  const save = useMutation({ mutationFn: () => post('profile', form), onSuccess: () => { qc.invalidateQueries({ queryKey: ['profile'] }); done() } })
  const field = (key: keyof ProfileHeader, label: string, rows = 1) => (
    <label className="block">
      <span className="text-[12px] font-medium text-ink-3">{label}</span>
      <textarea rows={rows} value={form[key] ?? ''} onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                className="mt-1 w-full resize-none rounded-control bg-subtle px-3 py-2.5 text-[15px] outline-none focus:ring-2 focus:ring-accent/40" />
    </label>
  )
  return (
    <Card className="space-y-3 p-4">
      {field('name', 'Naam (ondertekening van brieven)')}
      {field('pitch', 'In één zin', 2)}
      {field('now', 'Nu')}
      {field('education', 'Opleiding')}
      {field('next', 'Volgende stap', 2)}
      <div className="flex gap-2 pt-1">
        <Button onClick={() => save.mutate()} disabled={save.isPending}>Opslaan</Button>
        <Button tone="quiet" onClick={done}>Annuleren</Button>
      </div>
    </Card>
  )
}

function Evidence({ items }: { items: Data['evidence'] }) {
  const [all, setAll] = useState(false)
  const [open, setOpen] = useState<string | null>(null)
  const skills = useMemo(() => {
    const count = new Map<string, number>()
    items.forEach((e) => e.skills.forEach((s) => count.set(s, (count.get(s) ?? 0) + 1)))
    return [...count.entries()].sort((a, b) => b[1] - a[1]).slice(0, 8)
  }, [items])
  // Strongest proof for the directions you target first; trading projects support, they don't lead.
  const ranked = useMemo(() => [...items].sort((a, b) =>
    Number(b.verified) - Number(a.verified)
    || Number(a.skills.includes('Trading-Tech')) - Number(b.skills.includes('Trading-Tech'))
    || b.skills.length - a.skills.length), [items])
  if (!items.length) return null
  const shown = all ? ranked : ranked.slice(0, 6)
  return (
    <Section title="Bewijs" action={<span className="text-[13px] text-ink-3">{items.length} projecten</span>}>
      <div className="mb-4 flex flex-wrap gap-1.5">
        {skills.map(([s, n]) => <Pill key={s}>{s} <span className="tabular-nums text-ink-3">{n}</span></Pill>)}
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {shown.map((e) => (
          <button key={e.id} onClick={() => setOpen(open === e.id ? null : e.id)}
                  className="pressable flex flex-col rounded-card bg-surface p-4 text-left shadow-card">
            <span className="flex items-center gap-3">
              <Monogram name={e.title} size={36} />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[15px] font-semibold">{e.title}</span>
                <span className="block text-[12px] text-ink-3">{e.verified ? 'Geverifieerd' : KIND[e.kind] ?? e.kind}</span>
              </span>
            </span>
            <span className={clsx('mt-3 text-[13px] leading-relaxed text-ink-2', open !== e.id && 'line-clamp-3')}>{e.summary}</span>
            {e.skills.length > 0 && (
              <span className="mt-3 flex flex-wrap gap-1">
                {e.skills.slice(0, 3).map((x) => <span key={x} className="rounded-full bg-subtle px-2 py-0.5 text-[11px] font-medium text-ink-2">{x}</span>)}
              </span>
            )}
          </button>
        ))}
      </div>
      {items.length > 6 && (
        <button onClick={() => setAll(!all)} className="mx-auto mt-4 block rounded-full px-4 py-2 text-[14px] font-medium text-accent transition hover:bg-accent-soft">
          {all ? 'Minder tonen' : `Alle ${items.length} tonen`}
        </button>
      )}
    </Section>
  )
}

/* ---------- Zoekprofiel ---------- */

type Draft = {
  weights: Record<string, number>; commute: number; commuteLow: number; office: number; officePublic: number
  salaryMonth: number; longshots: number; exclude: string[]; titles: Record<string, string[]>; region: boolean; employers: string[]
  areas: Area[]; languages: string[]; maxYears: number; noSenior: boolean
}

type Area = 'nl' | 'remote_nl' | 'remote_eu' | 'remote_anywhere' | 'region_onsite' | 'region_remote'
const AREAS: { id: Area; title: string; hint: string; icon: ReactNode }[] = [
  { id: 'nl', title: 'Nederland', hint: 'Op locatie of hybride, binnen je reistijd', icon: <MapPin size={18} /> },
  { id: 'remote_nl', title: 'Remote vanuit Nederland', hint: 'Thuiswerken voor een Nederlandse werkgever', icon: <House size={18} /> },
  { id: 'remote_eu', title: 'Remote in Europa', hint: 'Werkgevers die in heel Europa aannemen', icon: <Globe size={18} /> },
  { id: 'remote_anywhere', title: 'Overal remote', hint: 'Geen woonplaatseis: ook te doen vanuit het buitenland', icon: <Plane size={18} /> },
  { id: 'region_onsite', title: 'Doelregio op locatie', hint: 'Werkgever in de regio uit je zoekprofiel (target_region), met visum via de werkgever', icon: <Building2 size={18} /> },
  { id: 'region_remote', title: 'Bedrijf in de doelregio, remote', hint: 'Gevestigd in de doelregio en remote werken mag', icon: <Laptop size={18} /> },
]
const LANGUAGES: { id: string; label: string }[] = [
  { id: 'dutch', label: 'Nederlands' }, { id: 'english', label: 'Engels' }, { id: 'german', label: 'Duits' },
  { id: 'french', label: 'Frans' }, { id: 'spanish', label: 'Spaans' }, { id: 'arabic', label: 'Arabisch' },
]

/** The profile in one plain sentence, so you can see at a glance what the radar is looking for. */
function profileSummary(d: Draft): string {
  const tracks = TRACK_ORDER.filter((t) => d.weights[t] > 0).sort((a, b) => d.weights[b] - d.weights[a]).map((t) => TRACK_LABEL[t].toLowerCase())
  const where = d.areas.map((a) => ({ nl: `Nederland (max. ${d.commute} min, ${d.office === 0 ? 'remote' : `${d.office} kantoordag${d.office === 1 ? '' : 'en'}`})`,
    remote_nl: 'remote vanuit Nederland', remote_eu: 'remote in Europa', remote_anywhere: 'overal remote',
    region_onsite: 'Doelregio op locatie', region_remote: 'Bedrijven in de doelregio met remote' }[a]))
  const list = (x: string[]) => (x.length <= 1 ? x.join('') : `${x.slice(0, -1).join(', ')} en ${x[x.length - 1]}`)
  return `${list(tracks).replace(/^./, (c) => c.toUpperCase()) || 'Alle richtingen'} in ${list(where)}, vanaf ${euro(d.salaryMonth)} per maand, `
    + `in het ${list(d.languages.map((l) => LANGUAGES.find((x) => x.id === l)?.label ?? l))}, zonder vacatures die ${d.maxYears}+ jaar ervaring in het vak vragen`
    + `${d.noSenior ? ' of een senior-rol zijn' : ''}.`
}

function draftFrom(config: Record<string, any>): Draft {
  const loc = config.location ?? {}
  return {
    weights: Object.fromEntries(TRACK_ORDER.map((t) => [t, Number(config.career_tracks?.[t]?.weight ?? 0)])),
    commute: loc.commute_max_minutes ?? 45,
    commuteLow: loc.commute_max_minutes_low_office ?? 60,
    office: (loc.reject_office_days_per_week_gte ?? 3) - 1,
    officePublic: (loc.public_sector_reject_office_days_per_week_gte ?? loc.reject_office_days_per_week_gte ?? 3) - 1,
    salaryMonth: Math.round(Number(config.preferences?.salary_hard_floor ?? 0) / 12),
    longshots: config.application?.max_longshots_per_run ?? 2,
    exclude: config.exclude_title_terms ?? [],
    titles: Object.fromEntries(TRACK_ORDER.map((t) => [t, config.career_tracks?.[t]?.titles ?? []])),
    region: Boolean(config.target_region?.enabled),
    employers: config.employer_sources?.recruitee ?? [],
    areas: (config.work_areas?.length ? config.work_areas
      : ['nl', 'remote_nl', 'remote_eu', 'remote_anywhere', ...(config.target_region?.enabled ? ['region_onsite', 'region_remote'] : [])]) as Area[],
    languages: config.preferences?.accepted_languages?.length ? config.preferences.accepted_languages : ['dutch', 'english'],
    maxYears: config.career_level?.experience_reject_years ?? 7,
    noSenior: config.career_level?.reject_too_senior ?? true,
  }
}

/** Option lists always contain the current value, so a value set elsewhere is never silently changed. */
function withCurrent(values: number[], current: number, label: (n: number) => string) {
  return [...new Set([...values, current])].sort((a, b) => a - b).map((v) => ({ value: v, label: label(v) }))
}

function SearchProfile({ data }: { data: Data }) {
  const qc = useQueryClient()
  const criteria = data.criteria
  const initial = useMemo(() => (criteria ? draftFrom(criteria.config) : null), [criteria])
  const [draft, setDraft] = useState<Draft | null>(initial)
  const [term, setTerm] = useState('')
  const [saved, setSaved] = useState<string | null>(null)
  useEffect(() => setDraft(initial), [initial])
  const save = useMutation({
    // Only what you touched is sent: a 30% weight shown as 'Normaal' must not quietly become 25%.
    mutationFn: (d: Draft) => {
      const was = initial!
      const same = (x: unknown, y: unknown) => JSON.stringify(x) === JSON.stringify(y)
      const weights = Object.fromEntries(Object.entries(d.weights).filter(([t, w]) => w !== was.weights[t]))
      return post<{ changed: boolean; note?: string }>('criteria', {
        track_weights: Object.keys(weights).length ? weights : undefined,
        commute_max_minutes: d.commute !== was.commute ? d.commute : undefined,
        commute_max_minutes_low_office: d.commuteLow !== was.commuteLow ? d.commuteLow : undefined,
        max_office_days: d.office !== was.office ? d.office : undefined,
        public_sector_max_office_days: d.officePublic !== was.officePublic ? d.officePublic : undefined,
        salary_floor_month: d.salaryMonth !== was.salaryMonth ? d.salaryMonth : undefined,
        max_longshots_per_run: d.longshots !== was.longshots ? d.longshots : undefined,
        exclude_title_terms: same(d.exclude, was.exclude) ? undefined : d.exclude,
        track_titles: (() => {
          const changed = Object.fromEntries(Object.entries(d.titles).filter(([t, list]) => !same(list, was.titles[t])))
          return Object.keys(changed).length ? changed : undefined
        })(),
        recruitee: same(d.employers, was.employers) ? undefined : d.employers,
        work_areas: same(d.areas, was.areas) ? undefined : d.areas,
        accepted_languages: same(d.languages, was.languages) ? undefined : d.languages,
        experience_reject_years: d.maxYears !== was.maxYears ? d.maxYears : undefined,
        reject_too_senior: d.noSenior !== was.noSenior ? d.noSenior : undefined,
      })
    },
    onSuccess: (r) => { setSaved(r.changed ? 'Opgeslagen. De radar zoekt hier morgen om 08:00 mee.' : 'Niets gewijzigd.'); qc.invalidateQueries({ queryKey: ['profile'] }) },
  })
  if (!criteria || !draft) return <Empty title="Nog geen zoekprofiel" />
  const dirty = JSON.stringify(draft) !== JSON.stringify(initial)
  const set = (patch: Partial<Draft>) => { setSaved(null); setDraft({ ...draft, ...patch }) }
  const addTerm = () => { const t = term.trim().toLowerCase(); if (t && !draft.exclude.includes(t)) set({ exclude: [...draft.exclude, t] }); setTerm('') }

  return (
    <div className="pb-24">
      <Card className="relative overflow-hidden p-5">
        <div className="pointer-events-none absolute -right-10 -top-16 size-48 rounded-full bg-accent/15 blur-3xl" />
        <p className="text-[12px] font-semibold uppercase tracking-wider text-accent">Je zoekt nu</p>
        <p className="mt-1.5 text-[16px] leading-relaxed">{profileSummary(draft)}</p>
        <p className="mt-2 text-[12px] text-ink-3">Wijzigingen gelden vanaf de volgende scan, elke ochtend om 08:00.</p>
      </Card>

      <Section title="Waar wil je werken?" action={<span className="text-[13px] text-ink-3">combineer zoveel je wilt</span>}>
        <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
          {AREAS.map((a) => {
            const on = draft.areas.includes(a.id)
            const toggle = (a: Area) => set({ areas: draft.areas.includes(a) ? draft.areas.filter((x) => x !== a) : AREAS.map((x) => x.id).filter((x) => x === a || draft.areas.includes(x)) })
            return (
              <button key={a.id} onClick={() => (on && draft.areas.length === 1) ? undefined : toggle(a.id)} aria-pressed={on}
                      className={clsx('pressable flex items-start gap-3 rounded-card p-4 text-left ring-1 transition',
                        on ? 'bg-accent-soft ring-accent/50' : 'bg-surface ring-line hover:ring-ink-3/40')}>
                <span className={clsx('grid size-10 shrink-0 place-items-center rounded-full transition', on ? 'bg-accent text-white' : 'bg-subtle text-ink-3')}>{a.icon}</span>
                <span className="min-w-0 flex-1">
                  <span className="block text-[15px] font-semibold">{a.title}</span>
                  <span className="block text-[12px] leading-snug text-ink-3">{a.hint}</span>
                </span>
                <span className={clsx('mt-1 grid size-5 shrink-0 place-items-center rounded-full ring-1', on ? 'bg-accent text-white ring-accent' : 'ring-line')}>
                  {on && <Check size={12} strokeWidth={3} />}
                </span>
              </button>
            )
          })}
        </div>
      </Section>

      <div className="mt-9 lg:grid lg:grid-cols-2 lg:items-start lg:gap-x-8">
      <div className="min-w-0">
      <Section title="Voorrang per richting">
        <div className="space-y-2.5">
          {TRACK_ORDER.map((t) => (
            <Card key={t} className="p-4">
              <div className="flex items-center gap-2">
                <span className="size-2.5 rounded-full" style={{ background: TRACK_COLOR[t] }} />
                <p className="text-[15px] font-semibold">{TRACK_LABEL[t]}</p>
              </div>
              <div className="mt-3"><Segmented value={nearest(draft.weights[t])} options={PRIORITY} onChange={(v) => set({ weights: { ...draft.weights, [t]: v } })} /></div>
              <TitleEditor titles={draft.titles[t]} onChange={(list) => set({ titles: { ...draft.titles, [t]: list } })} />
            </Card>
          ))}
        </div>
      </Section>

      <p className="mt-3 text-[12px] leading-snug text-ink-3">De functietitels bepalen waar de radar in de bronnen naar zoekt; de voorrang bepaalt wat bovenaan komt.</p>

      </div>
      <div className="mt-9 min-w-0 lg:mt-0">
      {draft.areas.includes('nl') && <Section title="Reizen en kantoor (Nederland)">
        <Card className="space-y-5 p-4">
          <Control label="Maximale reistijd (enkele reis)">
            <Segmented value={draft.commute} options={withCurrent([30, 45, 60], draft.commute, (n) => `${n} min`)} onChange={(v) => set({ commute: v })} />
          </Control>
          <Control label="Als je maximaal 1 dag naar kantoor hoeft">
            <Segmented value={draft.commuteLow} options={withCurrent([45, 60, 90], draft.commuteLow, (n) => `${n} min`)} onChange={(v) => set({ commuteLow: v })} />
          </Control>
          <Control label="Maximaal aantal kantoordagen per week">
            <Segmented value={draft.office} options={withCurrent([0, 1, 2, 3], draft.office, (n) => (n === 0 ? 'Remote' : `${n}`))} onChange={(v) => set({ office: v })} />
          </Control>
          <Control label="Bij de overheid (regio) mag het iets meer zijn">
            <Segmented value={draft.officePublic} options={withCurrent([1, 2, 3, 4], draft.officePublic, (n) => `${n}`)} onChange={(v) => set({ officePublic: v })} />
          </Control>
        </Card>
      </Section>}

      <Section title="Harde grenzen">
        <Card className="space-y-5 p-4">
          <Control label="Minimaal bruto per maand">
            <div className="flex items-center gap-3">
              <button onClick={() => set({ salaryMonth: Math.max(0, Math.ceil(draft.salaryMonth / 250) * 250 - 250) })} className="grid size-11 place-items-center rounded-full bg-subtle text-[20px] active:scale-95" aria-label="Lager">−</button>
              <div className="flex-1 text-center">
                <p className="text-[24px] font-semibold tabular-nums tracking-tight">{euro(draft.salaryMonth)}</p>
                <p className="text-[12px] text-ink-3">≈ {euro(draft.salaryMonth * 12)} per jaar, excl. vakantiegeld</p>
              </div>
              <button onClick={() => set({ salaryMonth: Math.floor(draft.salaryMonth / 250) * 250 + 250 })} className="grid size-11 place-items-center rounded-full bg-subtle text-[20px] active:scale-95" aria-label="Hoger">+</button>
            </div>
          </Control>
          <Control label="Talen waarin je werkt">
            <div className="flex flex-wrap gap-1.5">
              {LANGUAGES.map((l) => {
                const on = draft.languages.includes(l.id)
                return (
                  <button key={l.id} onClick={() => set({ languages: on ? draft.languages.filter((x) => x !== l.id) : [...draft.languages, l.id] })}
                          disabled={on && draft.languages.length === 1}
                          className={clsx('pressable rounded-full px-3 py-1.5 text-[13px] font-medium ring-1 transition',
                            on ? 'bg-accent-soft text-accent ring-accent/40' : 'bg-surface text-ink-2 ring-line hover:text-ink')}>
                    {on && <Check size={12} className="-ml-0.5 mr-1 inline" strokeWidth={3} />}{l.label}
                  </button>
                )
              })}
            </div>
            <p className="mt-2 text-[12px] text-ink-3">Vraagt een vacature een andere taal, dan valt hij af. Een taal "als pluspunt" telt niet.</p>
          </Control>
          <Control label="Maximaal gevraagde ervaring in precies dat vak">
            <Segmented value={draft.maxYears} options={withCurrent([2, 3, 4, 5], draft.maxYears, (n) => `${n - 1} jaar`)} onChange={(v) => set({ maxYears: v })} />
            <p className="mt-2 text-[12px] text-ink-3">Vraagt een vacature {draft.maxYears} jaar of meer in precies dit vak (bijvoorbeeld 3 jaar als customer success manager), dan valt hij af.</p>
          </Control>
          <Control label="Senior-, lead- en managerrollen">
            <Segmented value={draft.noSenior ? 'uit' : 'aan'} options={[{ value: 'uit', label: 'Niet tonen' }, { value: 'aan', label: 'Wel tonen' }]} onChange={(v) => set({ noSenior: v === 'uit' })} />
          </Control>
        </Card>
      </Section>

      <Section title="Bereik">
        <Card className="space-y-5 p-4">
          <Control label="Vacatures buiten Nederland in de dagselectie (incl. de doelregio)">
            <Segmented value={draft.longshots} options={withCurrent([0, 1, 2, 3], draft.longshots, (n) => `${n}`)} onChange={(v) => set({ longshots: v })} />
          </Control>
        </Card>
      </Section>

      <Section title="Werkgevers die je volgt">
        <EmployerEditor employers={draft.employers} onChange={(employers) => set({ employers })} />
      </Section>

      <Section title="Nooit tonen">
        <Card className="p-4">
          <p className="text-[13px] text-ink-3">Vacatures met deze woorden in de titel vallen af.</p>
          <div className="mt-3 flex flex-wrap gap-1.5">
            {draft.exclude.map((t) => (
              <button key={t} onClick={() => set({ exclude: draft.exclude.filter((x) => x !== t) })}
                      className="inline-flex items-center gap-1 rounded-full bg-subtle py-1 pl-3 pr-2 text-[13px] text-ink-2 transition hover:bg-negative-soft hover:text-negative active:scale-95">
                {t}<X size={13} className="text-ink-3" />
              </button>
            ))}
          </div>
          <form className="mt-3 flex items-center gap-2 rounded-full bg-subtle py-1 pl-4 pr-1" onSubmit={(e) => { e.preventDefault(); addTerm() }}>
            <input value={term} onChange={(e) => setTerm(e.target.value)} placeholder="Woord toevoegen" className="h-9 min-w-0 flex-1 bg-transparent text-[14px] outline-none placeholder:text-ink-3" />
            <button type="submit" disabled={!term.trim()} className="grid size-9 place-items-center rounded-full bg-ink text-canvas disabled:opacity-30" aria-label="Toevoegen"><Plus size={16} /></button>
          </form>
        </Card>
      </Section>

      <Section title="Geschiedenis">
        <Card className="divide-y divide-line overflow-hidden">
          {data.criteria_history.map((v) => (
            <div key={v.version} className="hoverable-row flex items-start gap-3 px-4 py-3">
              <span className="mt-0.5 rounded-full bg-subtle px-2 py-0.5 text-[11px] font-semibold tabular-nums text-ink-2">v{v.version}</span>
              <span className="min-w-0 flex-1 text-[14px]">{v.note || 'Versie'}</span>
              <span className="shrink-0 text-[12px] text-ink-3">{relative(v.created_at)}</span>
            </div>
          ))}
        </Card>
      </Section>

      </div>
      </div>

      {(dirty || saved || save.error) && (
        <div className="glass fixed inset-x-4 bottom-[calc(80px+env(safe-area-inset-bottom))] z-20 rounded-[24px] py-2 pl-4 pr-2 shadow-lift md:bottom-6 md:left-72 md:right-8">
          <div className="mx-auto flex max-w-2xl items-center gap-3">
            <p className="min-w-0 flex-1 text-[13px] text-ink-2">
              {save.error ? <span className="flex items-center gap-1.5 text-negative"><CircleAlert size={14} />{String(save.error.message)}</span>
                : saved ? <span className="flex items-center gap-1.5 text-positive"><Check size={14} />{saved}</span> : 'Niet opgeslagen wijzigingen'}
            </p>
            {dirty && <Button tone="quiet" onClick={() => setDraft(initial)}>Herstel</Button>}
            {dirty && <Button onClick={() => save.mutate(draft)} disabled={save.isPending}>{save.isPending ? 'Bezig' : 'Opslaan'}</Button>}
          </div>
        </div>
      )}
    </div>
  )
}

function Control({ label, children }: { label: string; children: ReactNode }) {
  return <div><p className="mb-2 text-[13px] font-medium text-ink-2">{label}</p>{children}</div>
}

/* ---------- Documenten ---------- */

function Documents({ data }: { data: Data }) {
  const letters = data.documents
  return (
    <>
      <div className="lg:grid lg:grid-cols-2 lg:items-start lg:gap-x-8 lg:[&>section]:mt-0">
      {data.cv.length > 0 && <Section title="CV's" action={<span className="text-[13px] text-ink-3">{data.cv.length}</span>}><CvList cv={data.cv} /></Section>}
      <Section title="Motivatiebrieven" action={<span className="text-[13px] text-ink-3">{letters.length}</span>}>
        {letters.length ? (
          <Card className="divide-y divide-line overflow-hidden">
            {letters.map((d) => (
              <a key={d.id} href={d.source === 'ai' && d.opportunity_id ? `#/kans/${d.opportunity_id}` : d.external_url ?? undefined}
                 target={d.source === 'ai' ? undefined : '_blank'} rel="noreferrer noopener" className="hoverable-row flex items-center gap-4 px-4 py-3.5">
                <Monogram name={d.company ?? d.title} size={38} logo={logoUrl(d)} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[15px] font-medium">{d.company ? companyName(d.company) : d.title}</span>
                  <span className="block text-[12px] text-ink-3">{d.kind === 'letter' ? 'Motivatiebrief' : d.kind} · {d.source === 'ai' ? 'in Career OS' : 'Google Drive'} · {relative(d.updated_at)}</span>
                </span>
                <Pill tone={d.status === 'approved' ? 'positive' : d.status === 'sent' ? 'neutral' : 'accent'}>
                  {d.status === 'sent' ? 'Verstuurd' : d.status === 'approved' ? 'Klaar' : 'Concept'}
                </Pill>
              </a>
            ))}
          </Card>
        ) : <Empty title="Nog geen brieven" />}
      </Section>
      </div>
    </>
  )
}

/* ---------- Groei ---------- */

function Growth({ data }: { data: Data }) {
  const [open, setOpen] = useState<string | null>(null)
  const status: Record<string, { label: string; tone: 'neutral' | 'accent' | 'positive' }> = {
    planned: { label: 'Gepland', tone: 'neutral' }, active: { label: 'Bezig', tone: 'accent' }, done: { label: 'Afgerond', tone: 'positive' }, paused: { label: 'Gepauzeerd', tone: 'neutral' },
  }
  if (!data.goals.length) return <Empty title="Nog geen ontwikkeldoelen" />
  return (
    <Card className="divide-y divide-line overflow-hidden">
      {data.goals.map((g) => (
        <div key={g.id}>
          <button onClick={() => setOpen(open === g.id ? null : g.id)} className="hoverable-row flex w-full items-center gap-3 px-4 py-3.5 text-left">
            <span className="grid size-9 shrink-0 place-items-center rounded-full bg-subtle text-ink-2"><Target size={16} /></span>
            <span className="min-w-0 flex-1 text-[15px] font-medium">{g.title}</span>
            <Pill tone={status[g.status]?.tone}>{status[g.status]?.label ?? g.status}</Pill>
          </button>
          {open === g.id && g.target && <p className="whitespace-pre-line px-4 pb-4 pl-[64px] text-[13px] leading-relaxed text-ink-2">{g.target}</p>}
        </div>
      ))}
    </Card>
  )
}

/* ---------- Systeem ---------- */

function SystemPanel() {
  const system = useQuery({ queryKey: ['system'], queryFn: () => get<System>('system') })
  const health = useQuery({ queryKey: ['health'], queryFn: () => get<Health>('health') })
  if (!system.data || !health.data) return <Skeleton />
  const names: Record<string, string> = {
    radar_scan: 'Radar-scan', assess_selected: 'AI-beoordeling', backup: 'Back-up', backup_verify: 'Hersteltest back-up',
    verify_liveness: 'Vacatures controleren', fetch_logos: "Logo's ophalen", refresh_texts: 'Volledige vacatureteksten',
    scan_mail: 'Gmail lezen', alerts: 'Meldingen',
  }
  const statusLabel: Record<string, string> = { success: 'Geslaagd', degraded: 'Deels', failed: 'Mislukt', running: 'Bezig' }
  const ok = health.data.checks.length === 0
  const ai = system.data.ai
  return (
    <>
      <div className="lg:grid lg:grid-cols-2 lg:items-start lg:gap-x-8">
      <div className="min-w-0">
      <div className={clsx('flex items-center gap-3 rounded-card p-4', ok ? 'bg-positive-soft text-positive' : 'bg-caution-soft text-caution')}>
        {ok ? <Check size={20} /> : <CircleAlert size={20} />}
        <div className="text-[14px]">
          <p className="font-semibold">{ok ? 'Alles werkt' : 'Aandacht nodig'}</p>
          {health.data.checks.map((c, i) => <p key={i}>{c.detail}</p>)}
        </div>
      </div>
      <Section title="Automatisch">
        <Card className="divide-y divide-line overflow-hidden">
          {system.data.runs.map((r) => (
            <div key={r.job} className="flex items-center gap-3 px-4 py-3.5">
              <span className={clsx('size-2 shrink-0 rounded-full', r.status === 'success' ? 'bg-positive' : r.status === 'failed' ? 'bg-negative' : 'bg-caution')} />
              <span className="min-w-0 flex-1 text-[15px]">{names[r.job] ?? r.job}</span>
              <span className="text-[13px] text-ink-3">{statusLabel[r.status] ?? r.status} · {relative(r.started_at)}</span>
            </div>
          ))}
        </Card>
      </Section>
      <GmailCard />

      <Section title="Weergave">
        <Card className="p-4"><AppearancePicker /></Card>
      </Section>

      <Section title="Verbruik">
        <Card className="p-4">
          <div className="flex items-center justify-between">
            <span className="text-[15px] font-medium">{ai.configured ? 'Actief' : 'Geen sleutel ingesteld'}</span>
            <span className="text-[13px] text-ink-3">{ai.model}</span>
          </div>
          <div className="mt-3 h-2 overflow-hidden rounded-full bg-subtle">
            <div className="h-full rounded-full bg-accent" style={{ width: `${Math.min(100, (ai.month_spend_usd / Math.max(ai.budget_usd, 1)) * 100)}%` }} />
          </div>
          <p className="mt-1.5 text-[12px] text-ink-3">$ {ai.month_spend_usd.toFixed(2)} van $ {ai.budget_usd.toFixed(0)} deze maand</p>
        </Card>
      </Section>
      </div>
      <div className="mt-9 min-w-0 lg:mt-0">
      <AIPanel />
      </div>
      </div>
    </>
  )
}

function AIPanel() {
  const qc = useQueryClient()
  const settings = useQuery({ queryKey: ['ai-settings'], queryFn: () => get<AISettings>('settings/ai') })
  const save = useMutation({
    mutationFn: (body: Partial<Pick<AISettings, 'model' | 'auto'>>) => post<AISettings>('settings/ai', body),
    onSuccess: (data) => { qc.setQueryData(['ai-settings'], data); qc.invalidateQueries({ queryKey: ['system'] }) },
  })
  const s = settings.data
  if (!s) return null
  return (
    <>
      <Section title="AI-model">
        <Card className="divide-y divide-line overflow-hidden">
          {s.options.map((m) => (
            <button key={m.id} onClick={() => save.mutate({ model: m.id })} disabled={save.isPending}
                    className="hoverable-row flex w-full items-center gap-3 px-4 py-3.5 text-left">
              <span className={clsx('grid size-5 shrink-0 place-items-center rounded-full border-2', s.model === m.id ? 'border-accent bg-accent' : 'border-line')}>
                {s.model === m.id && <span className="size-2 rounded-full bg-white" />}
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-[15px] font-medium">{m.label}</span>
                <span className="block text-[12px] text-ink-3">{m.note}</span>
              </span>
              {m.id.startsWith('openrouter/') ? <Pill>Betaald</Pill> : <Pill tone="positive">Abonnement</Pill>}
            </button>
          ))}
        </Card>
      </Section>
      <Section title="Automatisch beoordelen">
        <Card className="p-4">
          <Segmented value={s.auto} onChange={(auto) => save.mutate({ auto })}
                     options={[{ value: 'board', label: 'Hele bord' }, { value: 'selection', label: 'Topkeuzes' }, { value: 'off', label: 'Uit' }]} />
          <p className="mt-3 flex gap-2 text-[13px] leading-snug text-ink-3">
            <Sparkles size={14} className="mt-0.5 shrink-0 text-accent" />
            {s.auto === 'board' ? 'Elke nieuwe, bewaarde en lopende kans krijgt vanzelf een fit-rapport. De score op het bord komt dan van de AI.'
              : s.auto === 'selection' ? 'Alleen de topkeuzes van de dagelijkse scan worden beoordeeld; de rest op verzoek.'
              : 'Niets gaat vanzelf; je vraagt een beoordeling per vacature aan.'}
          </p>
        </Card>
      </Section>
    </>
  )
}

function TitleEditor({ titles, onChange }: { titles: string[]; onChange: (list: string[]) => void }) {
  const [open, setOpen] = useState(false)
  const [value, setValue] = useState('')
  const add = () => { const t = value.trim(); if (t && !titles.includes(t)) onChange([...titles, t]); setValue('') }
  return (
    <div className="mt-3">
      <button onClick={() => setOpen(!open)} className="flex w-full items-center justify-between text-left text-[13px] text-ink-3">
        <span className="min-w-0 flex-1 truncate">{open ? 'Functietitels' : titles.slice(0, 3).join(' · ') + (titles.length > 3 ? ` +${titles.length - 3}` : '')}</span>
        <span className="ml-2 flex shrink-0 items-center gap-1 font-medium text-accent">{open ? 'Klaar' : `${titles.length} titels`}<ChevronDown size={14} className={clsx('transition-transform', open && 'rotate-180')} /></span>
      </button>
      {open && (
        <div className="mt-2.5">
          <div className="flex flex-wrap gap-1.5">
            {titles.map((t) => (
              <button key={t} onClick={() => titles.length > 1 && onChange(titles.filter((x) => x !== t))} disabled={titles.length <= 1}
                      className="inline-flex items-center gap-1 rounded-full bg-subtle py-1 pl-3 pr-2 text-[13px] text-ink-2 transition hover:bg-negative-soft hover:text-negative active:scale-95">
                {t}{titles.length > 1 && <X size={13} className="text-ink-3" />}
              </button>
            ))}
          </div>
          <form className="mt-2 flex items-center gap-2 rounded-full bg-subtle py-1 pl-4 pr-1" onSubmit={(e) => { e.preventDefault(); add() }}>
            <input value={value} onChange={(e) => setValue(e.target.value)} placeholder="Functietitel toevoegen" className="h-8 min-w-0 flex-1 bg-transparent text-[13px] outline-none placeholder:text-ink-3" />
            <button type="submit" disabled={!value.trim()} className="grid size-8 place-items-center rounded-full bg-ink text-canvas disabled:opacity-30" aria-label="Toevoegen"><Plus size={15} /></button>
          </form>
        </div>
      )}
    </div>
  )
}

function AppearancePicker() {
  const [theme] = useTheme()
  return <Segmented<Theme> value={theme} onChange={setTheme}
                           options={[{ value: 'system', label: 'Systeem' }, { value: 'light', label: 'Licht' }, { value: 'dark', label: 'Donker' }]} />
}

function EmployerEditor({ employers, onChange }: { employers: string[]; onChange: (list: string[]) => void }) {
  const [value, setValue] = useState('')
  const [state, setState] = useState<{ busy?: boolean; error?: string; added?: string }>({})
  const add = async () => {
    const slug = value.trim().toLowerCase().replace(/^https?:\/\//, '').replace(/\.recruitee\.com.*$/, '')
    if (!slug || employers.includes(slug)) { setValue(''); return }
    setState({ busy: true })
    try {
      const r = await get<{ ok: boolean; company?: string; offers?: number }>(`employers/recruitee/${encodeURIComponent(slug)}`)
      if (!r.ok) { setState({ error: `"${slug}" staat niet op Recruitee.` }); return }
      onChange([...employers, slug]); setValue('')
      setState({ added: `${r.company} toegevoegd · ${r.offers} open vacature${r.offers === 1 ? '' : 's'}` })
    } catch { setState({ error: 'Controleren lukte niet; probeer het opnieuw.' }) }
  }
  return (
    <Card className="p-4">
      <p className="text-[13px] text-ink-3">De radar haalt elke ochtend alle vacatures op van deze werkgevers (via hun Recruitee-carrièresite), los van de zoektermen.</p>
      <div className="mt-3 flex flex-wrap gap-1.5">
        {employers.map((e) => (
          <button key={e} onClick={() => onChange(employers.filter((x) => x !== e))}
                  className="inline-flex items-center gap-1 rounded-full bg-subtle py-1 pl-3 pr-2 text-[13px] text-ink-2 transition hover:bg-negative-soft hover:text-negative active:scale-95">
            {e}<X size={13} className="text-ink-3" />
          </button>
        ))}
        {!employers.length && <span className="text-[13px] text-ink-3">Nog geen werkgevers.</span>}
      </div>
      <form className="mt-3 flex items-center gap-2 rounded-full bg-subtle py-1 pl-4 pr-1" onSubmit={(e) => { e.preventDefault(); add() }}>
        <input value={value} onChange={(e) => { setValue(e.target.value); setState({}) }} placeholder="Naam op Recruitee, bijv. centric"
               className="h-9 min-w-0 flex-1 bg-transparent text-[14px] outline-none placeholder:text-ink-3" />
        <button type="submit" disabled={!value.trim() || state.busy} className="grid size-9 place-items-center rounded-full bg-ink text-canvas transition hover:shadow-lift disabled:opacity-30" aria-label="Toevoegen"><Plus size={16} /></button>
      </form>
      {state.error && <p className="mt-2 text-[13px] text-negative">{state.error}</p>}
      {state.added && <p className="mt-2 text-[13px] text-positive">{state.added}. Vergeet niet op te slaan.</p>}
    </Card>
  )
}
