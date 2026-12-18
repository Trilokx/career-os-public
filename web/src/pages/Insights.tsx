import { useEffect, useState, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Clock, Lightbulb, MessageCircle, Minus, Plus, Send, Users } from 'lucide-react'
import { get, post, shortDate, TRACK_COLOR, TRACK_LABEL, type Insights as Data } from '../api'
import { Button, Card, Empty, Page, Section, Skeleton } from '../ui'

const pct = (n: number, d: number) => (d ? Math.round((n / d) * 100) : 0)
const SOURCE_LABEL: Record<string, string> = {
  'government-nl': 'Overheid NL', 'employer-nl': 'Werkgevers NL', 'ats-scrapers-hosted': 'Internationale ATS-feed',
  notion: 'Archief (v1)', 'mail-alert': 'Mail-alerts', 'remote-boards': 'Remote-boards',
}

/** True one frame after mount, so bars and rings can animate from zero. */
function useMounted() {
  const [on, setOn] = useState(false)
  useEffect(() => { const id = requestAnimationFrame(() => setOn(true)); return () => cancelAnimationFrame(id) }, [])
  return on
}

function useCountUp(target: number, ms = 700) {
  const [value, setValue] = useState(0)
  useEffect(() => {
    let frame = 0
    const start = performance.now()
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / ms)
      setValue(Math.round(target * (1 - Math.pow(1 - t, 3))))
      if (t < 1) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [target, ms])
  return value
}

export default function Insights() {
  const data = useQuery({ queryKey: ['insights'], queryFn: () => get<Data>('insights') })
  const d = data.data
  if (!d) return <Page eyebrow="Werkt je aanpak?" title="Koers"><Skeleton rows={3} tall /></Page>
  const nothing = d.totals.submitted === 0 && d.per_track.every((x) => x.assessed === 0)

  return (
    <Page eyebrow="Werkt je aanpak?" title="Koers">
      <Hero d={d} />
      {nothing ? (
        <div className="mt-9"><Empty title="Nog te weinig om iets te zeggen">Zodra de AI vacatures beoordeelt en je sollicitaties verstuurt, zie je hier wat werkt.</Empty></div>
      ) : (
        <>
          <div className="mt-9 lg:grid lg:grid-cols-2 lg:items-start lg:gap-x-8 lg:[&>section]:mt-0">
            <Funnel d={d} />
            <Insight d={d} />
          </div>
          <Directions d={d} />
          <div className="mt-9 lg:grid lg:grid-cols-2 lg:items-start lg:gap-x-8 lg:[&>section]:mt-0">
            <Sources d={d} />
            <Rhythm d={d} />
          </div>
        </>
      )}
    </Page>
  )
}

/* ---------- this week ---------- */

function Hero({ d }: { d: Data }) {
  const t = d.totals
  const [editing, setEditing] = useState(false)
  const on = useMounted()
  const progress = Math.min(1, d.goal.this_week / Math.max(1, d.goal.target))
  const left = Math.max(0, d.goal.target - d.goal.this_week)
  const r = 44, c = 2 * Math.PI * r
  return (
    <div className="grid gap-3 md:grid-cols-[minmax(0,300px)_minmax(0,1fr)]">
      <div className="relative overflow-hidden rounded-[24px] p-5 text-white shadow-lift"
           style={{ background: 'linear-gradient(140deg, #0c0a09 0%, #1c1917 45%, #3730a3 130%)' }}>
        <div className="pointer-events-none absolute -right-16 -top-20 size-56 rounded-full bg-indigo-500/25 blur-3xl" />
        <p className="relative text-[12px] font-medium uppercase tracking-wide text-white/60">Deze week</p>
        <div className="relative mt-3 flex items-center gap-4">
          <button onClick={() => setEditing(!editing)} aria-label="Weekdoel aanpassen" className="group relative grid size-[104px] shrink-0 place-items-center transition-transform hover:scale-[1.03]">
            <svg width="104" height="104" className="-rotate-90">
              <circle cx="52" cy="52" r={r} fill="none" stroke="rgb(255 255 255 / 0.12)" strokeWidth="9" />
              <circle cx="52" cy="52" r={r} fill="none" stroke="#8b8cff" strokeWidth="9" strokeLinecap="round" strokeDasharray={c}
                      strokeDashoffset={c * (1 - (on ? progress : 0))} className="transition-[stroke-dashoffset] duration-1000 ease-out" />
            </svg>
            <span className="absolute text-center">
              <span className="block text-[26px] font-semibold leading-none tabular-nums">{d.goal.this_week}</span>
              <span className="block text-[11px] text-white/60 transition group-hover:text-white">van {d.goal.target}</span>
            </span>
          </button>
          <div className="min-w-0">
            <p className="text-[15px] font-semibold leading-snug">
              {left === 0 ? 'Weekdoel gehaald' : `Nog ${left} sollicitatie${left === 1 ? '' : 's'} voor je weekdoel`}
            </p>
            <p className="mt-1 text-[12px] text-white/60">Tik op de ring om je doel te wijzigen.</p>
          </div>
        </div>
        {editing && <GoalEditor target={d.goal.target} done={() => setEditing(false)} />}
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Kpi icon={<Send size={16} />} tone="#6366f1" label="Verstuurd" value={t.submitted} hint={t.waiting ? `${t.waiting} wachten op antwoord` : undefined} />
        <Kpi icon={<MessageCircle size={16} />} tone="#16a34a" label="Reactie" value={pct(t.responses, t.submitted)} suffix="%" hint={`${t.responses} van ${t.submitted}`} />
        <Kpi icon={<Users size={16} />} tone="#ec4899" label="Gesprekken" value={t.interviews} hint={t.offers ? `${t.offers} aanbod` : 'nog geen'} />
        <Kpi icon={<Clock size={16} />} tone="#f59e0b" label="Reactietijd" value={t.median_days_to_response ?? 0} suffix=" d"
             hint={t.median_days_to_response == null ? 'nog geen reacties' : 'mediaan na versturen'} empty={t.median_days_to_response == null} />
      </div>
    </div>
  )
}

function GoalEditor({ target, done }: { target: number; done: () => void }) {
  const qc = useQueryClient()
  const [value, setValue] = useState(target)
  const save = useMutation({ mutationFn: () => post('settings/goal', { target: value }), onSuccess: () => { qc.invalidateQueries({ queryKey: ['insights'] }); done() } })
  return (
    <div className="relative mt-4 flex items-center gap-2 rounded-[16px] bg-white/10 p-2">
      <button onClick={() => setValue(Math.max(1, value - 1))} aria-label="Minder" className="grid size-9 place-items-center rounded-full bg-white/10 transition hover:bg-white/20"><Minus size={15} /></button>
      <span className="flex-1 text-center text-[14px] font-semibold tabular-nums">{value} per week</span>
      <button onClick={() => setValue(Math.min(50, value + 1))} aria-label="Meer" className="grid size-9 place-items-center rounded-full bg-white/10 transition hover:bg-white/20"><Plus size={15} /></button>
      <Button size="sm" tone="inverse" onClick={() => save.mutate()} disabled={save.isPending}>Opslaan</Button>
    </div>
  )
}

function Kpi({ icon, tone, label, value, suffix = '', hint, empty }: { icon: ReactNode; tone: string; label: string; value: number; suffix?: string; hint?: string; empty?: boolean }) {
  const shown = useCountUp(value)
  return (
    <Card className="pressable p-4">
      <span className="grid size-8 place-items-center rounded-full text-white" style={{ background: tone }}>{icon}</span>
      <p className="mt-3 text-[28px] font-semibold leading-none tabular-nums tracking-tight">{empty ? '—' : `${shown}${suffix}`}</p>
      <p className="mt-1.5 text-[13px] font-medium text-ink-2">{label}</p>
      {hint && <p className="text-[12px] text-ink-3">{hint}</p>}
    </Card>
  )
}

/* ---------- funnel ---------- */

function Funnel({ d }: { d: Data }) {
  const on = useMounted()
  const t = d.totals
  const steps = [
    { label: 'Verstuurd', value: t.submitted, color: '#6366f1' },
    { label: 'Reactie', value: t.responses, color: '#16a34a' },
    { label: 'Gesprek', value: t.interviews, color: '#ec4899' },
    { label: 'Aanbod', value: t.offers, color: '#f59e0b' },
  ]
  return (
    <Section title="Trechter">
      <Card className="p-4">
        {steps.map((s, i) => (
          <div key={s.label}>
            {i > 0 && <p className="py-1 pl-[88px] text-[11px] font-medium text-ink-3">↓ {pct(s.value, steps[i - 1].value)}% verder</p>}
            <div className="group flex items-center gap-3">
              <span className="w-[76px] shrink-0 text-[13px] text-ink-2">{s.label}</span>
              <div className="h-7 flex-1 overflow-hidden rounded-[8px] bg-subtle">
                <div className="flex h-full items-center rounded-[8px] px-2 text-[12px] font-semibold text-white transition-[width,filter] duration-700 ease-out group-hover:brightness-110"
                     style={{ width: `${on ? Math.max(s.value ? 8 : 0, pct(s.value, Math.max(1, t.submitted))) : 0}%`, background: s.color }}>
                  {s.value > 0 && s.value}
                </div>
              </div>
            </div>
          </div>
        ))}
      </Card>
    </Section>
  )
}

/* ---------- what the data says ---------- */

function Insight({ d }: { d: Data }) {
  const lines: string[] = []
  const t = d.totals
  const tracks = d.per_track.filter((x) => x.track !== 'unknown')
  const answered = tracks.filter((x) => x.submitted >= 2).sort((a, b) => pct(b.responded, b.submitted) - pct(a.responded, a.submitted))
  if (answered.length > 1 && answered[0].responded > 0) lines.push(`${TRACK_LABEL[answered[0].track]} geeft de meeste reacties: ${pct(answered[0].responded, answered[0].submitted)}% van je sollicitaties.`)
  if (t.submitted >= 5 && t.interviews === 0) lines.push(`${t.submitted} sollicitaties en nog geen gesprek. Stuur bij: minder longshots, meer rollen die aansluiten op je ervaring.`)
  const silent = tracks.filter((x) => x.assessed >= 5 && x.apply === 0)
  if (silent.length) lines.push(`${silent.map((x) => TRACK_LABEL[x.track]).join(' en ')}: geen enkel 'solliciteren'-oordeel in ${silent.reduce((s, x) => s + x.assessed, 0)} beoordelingen. Overweeg minder voorrang of andere functietitels.`)
  const best = tracks.filter((x) => x.assessed >= 3).sort((a, b) => Number(b.avg_fit) - Number(a.avg_fit))[0]
  if (best && Number(best.avg_fit) >= 2.5) lines.push(`De AI ziet de beste match in ${TRACK_LABEL[best.track]} (gemiddeld ${best.avg_fit}/5).`)
  const src = d.per_source.filter((x) => x.candidates >= 3).sort((a, b) => b.kept / b.candidates - a.kept / a.candidates)[0]
  if (src && src.kept > 0) lines.push(`${SOURCE_LABEL[src.source] ?? src.source} levert verhoudingsgewijs de meeste kansen die je bewaart.`)
  if (t.waiting > 0 && t.median_days_to_response) lines.push(`${t.waiting} sollicitatie${t.waiting === 1 ? ' wacht' : 's wachten'} op antwoord; reacties komen meestal binnen ${t.median_days_to_response} dagen.`)
  return (
    <Section title="Wat valt op">
      {lines.length ? (
        <Card className="divide-y divide-line overflow-hidden">
          {lines.slice(0, 4).map((l, i) => (
            <p key={i} className="hoverable-row flex gap-3 px-4 py-3.5 text-[14px] leading-snug">
              <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-full bg-accent-soft text-accent"><Lightbulb size={14} /></span>{l}
            </p>
          ))}
        </Card>
      ) : <Empty title="Nog geen duidelijke patronen">Na een paar weken sollicitaties zie je hier wat werkt.</Empty>}
    </Section>
  )
}

/* ---------- directions ---------- */

const VERDICTS = [['apply', '#16a34a'], ['stretch', '#f59e0b'], ['skip', '#a1a1aa']] as const

function Directions({ d }: { d: Data }) {
  const on = useMounted()
  const tracks = d.per_track.filter((x) => x.track !== 'unknown' || x.submitted > 0)
  if (!tracks.length) return null
  return (
    <Section title="Per richting">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {tracks.map((x) => {
          const color = TRACK_COLOR[x.track] ?? TRACK_COLOR.unknown
          const total = Math.max(1, x.apply + x.stretch + x.skip)
          return (
            <Card key={x.track} className="pressable overflow-hidden">
              <div className="h-1" style={{ background: color }} />
              <div className="p-4">
                <p className="flex items-center gap-2 text-[15px] font-semibold"><span className="size-2.5 rounded-full" style={{ background: color }} />{TRACK_LABEL[x.track] ?? 'Overig'}</p>
                <div className="mt-3 flex h-2 overflow-hidden rounded-full bg-subtle">
                  {VERDICTS.map(([k, c]) => (
                    <div key={k} className="transition-[width] duration-700 ease-out" style={{ width: `${on ? (x[k] / total) * 100 : 0}%`, background: c }} />
                  ))}
                </div>
                <p className="mt-1.5 text-[11px] text-ink-3">{x.apply} solliciteren · {x.stretch} stretch · {x.skip} overslaan</p>
                <div className="mt-3 grid grid-cols-3 gap-2 text-center">
                  <Mini label="AI-fit" value={x.avg_fit != null ? `${x.avg_fit}` : '—'} />
                  <Mini label="Verstuurd" value={`${x.submitted}`} />
                  <Mini label="Reactie" value={x.submitted ? `${pct(x.responded, x.submitted)}%` : '—'} />
                </div>
              </div>
            </Card>
          )
        })}
      </div>
    </Section>
  )
}

function Mini({ label, value }: { label: string; value: string }) {
  return <div className="rounded-[12px] bg-subtle px-2 py-2"><p className="text-[15px] font-semibold tabular-nums">{value}</p><p className="text-[11px] text-ink-3">{label}</p></div>
}

/* ---------- sources ---------- */

function Sources({ d }: { d: Data }) {
  const on = useMounted()
  if (!d.per_source.length) return null
  const max = Math.max(1, ...d.per_source.map((s) => s.candidates))
  return (
    <Section title="Bronnen (14 dagen)">
      <Card className="divide-y divide-line overflow-hidden">
        {d.per_source.map((s) => (
          <div key={s.source} className="hoverable-row px-4 py-3.5">
            <div className="flex items-baseline justify-between gap-3">
              <span className="truncate text-[14px] font-medium">{SOURCE_LABEL[s.source] ?? s.source}</span>
              <span className="shrink-0 text-[12px] tabular-nums text-ink-3">{s.candidates} kandidaten · {s.kept} bewaard · {s.applied} verstuurd</span>
            </div>
            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-subtle">
              <div className="h-full rounded-full bg-accent transition-[width] duration-700 ease-out" style={{ width: `${on ? (s.candidates / max) * 100 : 0}%` }} />
            </div>
          </div>
        ))}
      </Card>
    </Section>
  )
}

/* ---------- rhythm ---------- */

const SERIES = [
  { key: 'assessed', label: 'Beoordeeld', color: 'color-mix(in srgb, var(--color-accent) 35%, transparent)' },
  { key: 'saved', label: 'Bewaard', color: '#0ea5e9' },
  { key: 'submitted', label: 'Verstuurd', color: 'var(--color-accent)' },
  { key: 'responses', label: 'Reactie', color: '#16a34a' },
] as const

function Rhythm({ d }: { d: Data }) {
  const on = useMounted()
  const max = Math.max(1, ...d.weeks.map((w) => Math.max(w.assessed, w.saved, w.submitted, w.responses)))
  return (
    <Section title="Ritme (8 weken)">
      <Card className="p-4">
        <div className="flex h-40 items-end gap-1.5 pt-2">
          {d.weeks.map((w, i) => (
            <div key={w.week} className="group relative flex h-full flex-1 flex-col items-center gap-1.5">
              <div className="flex w-full flex-1 items-end justify-center gap-[2px] rounded-[6px] transition-colors group-hover:bg-subtle/70">
                {SERIES.map((s) => (
                  <div key={s.key} className="w-full max-w-[9px] rounded-t-[3px] transition-[height] duration-700 ease-out"
                       style={{ height: `${on ? (w[s.key] / max) * 100 : 0}%`, background: s.color }} />
                ))}
              </div>
              <span className="text-[10px] text-ink-3">{shortDate(w.week)}</span>
              <div className={`pointer-events-none absolute bottom-full z-10 mb-1 w-36 translate-y-1 rounded-[12px] ${i < 2 ? 'left-0' : i > d.weeks.length - 3 ? 'right-0' : 'left-1/2 -translate-x-1/2'} bg-ink p-2.5 text-[11px] text-canvas opacity-0 shadow-lift transition-all duration-200 group-hover:translate-y-0 group-hover:opacity-100`}>
                <p className="mb-1 font-semibold">Week van {shortDate(w.week)}</p>
                {SERIES.map((s) => <p key={s.key} className="flex justify-between"><span>{s.label}</span><span className="tabular-nums">{w[s.key]}</span></p>)}
              </div>
            </div>
          ))}
        </div>
        <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-ink-3">
          {SERIES.map((s) => <span key={s.key} className="flex items-center gap-1.5"><span className="size-2 rounded-sm" style={{ background: s.color }} />{s.label}</span>)}
        </div>
      </Card>
    </Section>
  )
}
