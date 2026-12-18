import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, BadgeCheck, BellRing, CalendarClock, Clock, Euro, House, Send, Sparkles } from 'lucide-react'
import { companyName, daysSince, logoUrl, placeLabel, daysUntil, get, post, relative, salaryLabel, STAGE_LABEL, workLabel, type Health, type Item, type Sent, type Today as TodayData } from '../api'
import { Button, Card, Empty, LinkAction, MatchRing, Monogram, Page, Pill, Row, RowList, Section, Skeleton, StagePill, ThemeButton, useTriage, Wordmark } from '../ui'
import { go } from '../router'
import { MailSection } from './Mail'

function greeting() {
  const h = new Date().getHours()
  return h < 6 ? 'Goedenacht' : h < 12 ? 'Goedemorgen' : h < 18 ? 'Goedemiddag' : 'Goedenavond'
}

function deadline(item: Item): string | null {
  const d = daysUntil(item.closes_at)
  if (d == null || d < 0) return null
  return d === 0 ? 'Sluit vandaag' : d === 1 ? 'Sluit morgen' : `Nog ${d} dagen`
}

export default function Today() {
  const today = useQuery({ queryKey: ['today'], queryFn: () => get<TodayData>('today') })
  const health = useQuery({ queryKey: ['health'], queryFn: () => get<Health>('health') })
  const long = new Date().toLocaleDateString('nl-NL', { weekday: 'long', day: 'numeric', month: 'long' })
  const d = today.data

  return (
    <Page>
      <div className="mb-7 flex items-center justify-between md:hidden">
        <Wordmark />
        <div className="flex items-center gap-2"><StatusDot health={health.data} /><ThemeButton /></div>
      </div>
      <p className="text-[13px] font-medium text-ink-3">{long.charAt(0).toUpperCase() + long.slice(1)}</p>
      <h1 className="mt-0.5 text-display font-semibold">{greeting()}</h1>
      {d && <Brief d={d} />}
      {!d ? <div className="mt-7"><Skeleton rows={2} tall /></div> : (
        // Desktop: what to act on (left), how it is going (right). Phone: one column in that order.
        <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_360px] lg:items-start lg:gap-10 xl:grid-cols-[minmax(0,1fr)_400px]">
          <div className="min-w-0">
          <div className="mt-7">{d.focus && <Focus focus={d.focus} />}</div>

          <MailSection />

          {d.todo.length > (d.focus?.kind === 'ready' || d.focus?.kind === 'prepare' ? 1 : 0) && (
            <Section title="Aan de slag">
              <RowList>
                {d.todo.filter((x) => x.id !== d.focus?.item.id).map((item) => (
                  <Row key={item.id} item={item} meta={deadline(item) ? <Pill tone="caution">{deadline(item)}</Pill> : <StagePill stage={item.stage} />} />
                ))}
              </RowList>
            </Section>
          )}

          <Section title="Topkeuzes van vandaag"
                   action={d.more > 0 ? <LinkAction onClick={() => go('/kansen')}>Nog {d.more}</LinkAction> : undefined}>
            {d.picks.length ? (
              <div className="no-scrollbar -mx-5 -mt-1.5 flex snap-x snap-mandatory gap-3 overflow-x-auto px-5 pb-3 pt-1.5 md:mx-0 md:grid md:grid-cols-2 md:overflow-visible md:px-0">
                {d.picks.map((item) => <PickCard key={item.id} item={item} />)}
              </div>
            ) : <Empty title="Alles bekeken">Morgenochtend om 08:00 zoekt de radar opnieuw.</Empty>}
          </Section>

 </div>
          <aside className="min-w-0 lg:sticky lg:top-8 lg:mt-7">
          <Section title="Voortgang" action={<LinkAction onClick={() => { try { localStorage.setItem('kansen-mode', 'bord') } catch { /* private mode */ } go('/kansen') }}>Bord</LinkAction>}>
            <PipelineSummary p={d.pipeline} />
          </Section>

          {d.follow_up.length > 0 && (
            <Section title="Opvolgen">
              <RowList>
                {d.follow_up.map((item) => (
                  <Row key={item.id} item={item} meta={<Pill tone="caution">{daysSince(item.submitted_at)} d</Pill>} />
                ))}
              </RowList>
            </Section>
          )}

          {d.silent.length > 0 && <Silent items={d.silent} />}

          {d.inbox.length > 0 && (
            <Section title="Recent">
              <RowList>
                {d.inbox.map((e, i) => (
                  <button key={i} onClick={() => e.opportunity_id && go(`/kans/${e.opportunity_id}`)}
                          className="flex w-full items-center justify-between gap-3 px-4 py-3.5 text-left">
                    <span className="min-w-0">
                      <span className="block truncate text-[15px]">{e.summary}</span>
                      {e.title && <span className="block truncate text-[13px] text-ink-3">{e.title} · {companyName(e.company ?? '')}</span>}
                    </span>
                    <span className="shrink-0 text-[12px] text-ink-3">{relative(e.occurred_at)}</span>
                  </button>
                ))}
              </RowList>
            </Section>
          )}

          <Status health={health.data} scanned={d.last_scan?.at} />
          </aside>
        </div>
      )}
    </Page>
  )
}

/** One line that says what today holds, so the page reads as a briefing instead of a list. */
function Brief({ d }: { d: TodayData }) {
  const fresh = d.picks.length + d.more
  const soon = d.todo.filter((x) => { const n = daysUntil(x.closes_at); return n != null && n >= 0 && n <= 7 }).length
  const items = [
    fresh > 0 && { icon: <Sparkles size={14} />, text: `${fresh} nieuwe ${fresh === 1 ? 'kans' : 'kansen'}`, tone: 'text-accent' },
    soon > 0 && { icon: <CalendarClock size={14} />, text: `${soon} deadline${soon === 1 ? '' : 's'} deze week`, tone: 'text-caution' },
    d.follow_up.length > 0 && { icon: <BellRing size={14} />, text: `${d.follow_up.length} opvolgen`, tone: 'text-ink-2' },
  ].filter(Boolean) as { icon: React.ReactNode; text: string; tone: string }[]
  if (!items.length) return <p className="mt-2 text-[15px] text-ink-2">Niets dringends vandaag.</p>
  return (
    <div className="mt-3 flex flex-wrap gap-1.5">
      {items.map((x) => (
        <span key={x.text} className={`inline-flex items-center gap-1.5 rounded-full bg-surface px-3 py-1.5 text-[13px] font-medium shadow-card ${x.tone}`}>{x.icon}{x.text}</span>
      ))}
    </div>
  )
}

function StatusDot({ health }: { health?: Health }) {
  const ok = (health?.checks.length ?? 0) === 0
  return (
    <button onClick={() => go('/dossier/systeem')} aria-label={ok ? 'Alles draait' : 'Aandacht nodig'}
            className="glass flex h-9 items-center gap-2 rounded-full px-3 text-[12px] font-medium text-ink-2 shadow-card">
      <span className={`size-2 rounded-full ${ok ? 'bg-positive' : 'bg-caution'}`} />{ok ? 'Live' : 'Check'}
    </button>
  )
}

function Focus({ focus }: { focus: NonNullable<TodayData['focus']> }) {
  const { item, kind } = focus
  const label = { ready: 'Klaar om te versturen', prepare: 'Afmaken', follow_up: 'Tijd om op te volgen', pick: 'Beste kans vandaag' }[kind]
  const facts = [
    deadline(item),
    kind === 'follow_up' ? `${daysSince(item.submitted_at)} dagen geleden verstuurd` : null,
    item.signals?.commute_minutes != null ? `${item.signals.commute_minutes} min` : null,
    salaryLabel(item.signals),
  ].filter(Boolean) as string[]
  return (
    <div onClick={() => go(`/kans/${item.id}`)}
         className="relative cursor-pointer overflow-hidden rounded-[24px] p-5 text-white shadow-lift transition-transform active:scale-[0.99]"
         style={{ background: 'linear-gradient(135deg, #1e1b4b 0%, #3730a3 48%, #6d28d9 100%)' }}>
      <div className="pointer-events-none absolute -right-16 -top-20 size-56 rounded-full bg-white/10 blur-2xl" />
      <div className="relative">
        <Pill tone="inverse" icon={kind === 'ready' ? <Send size={12} /> : undefined}>{label}</Pill>
        {kind === 'prepare' && item.stage && <span className="ml-2 text-[12px] text-white/60">{STAGE_LABEL[item.stage]}</span>}
        <div className="mt-5 flex items-center gap-3">
          <Monogram name={item.company} size={40} logo={logoUrl(item)} />
          <p className="truncate text-[14px] text-white/75">{companyName(item.company)}</p>
        </div>
        <p className="mt-3 text-title font-semibold">{item.title}</p>
        {facts.length > 0 && <div className="mt-4 flex flex-wrap gap-1.5">{facts.map((f) => <Pill key={f} tone="inverse">{f}</Pill>)}</div>}
        <div className="mt-5"><Button tone="inverse">Bekijken <ArrowRight size={16} /></Button></div>
      </div>
    </div>
  )
}

function PickCard({ item }: { item: Item }) {
  const triage = useTriage()
  const work = workLabel(item.signals)
  const salary = salaryLabel(item.signals)
  const due = deadline(item)
  return (
    <Card className="flex w-[84%] shrink-0 snap-center flex-col p-4 md:w-auto" onClick={() => go(`/kans/${item.id}`)}>
      <div className="flex items-start justify-between">
        <Monogram name={item.company} logo={logoUrl(item)} />
        <MatchRing item={item} />
      </div>
      <p className="mt-4 line-clamp-2 text-[17px] font-semibold leading-snug tracking-tight">{item.title}</p>
      <p className="mt-1 truncate text-[13px] text-ink-3">{companyName(item.company)}{placeLabel(item.location) && ` · ${placeLabel(item.location)}`}</p>
      <div className="mt-4 grid grid-cols-2 gap-x-3 gap-y-2 text-[13px] text-ink-2">
        {item.signals?.commute_minutes != null && <Fact icon={<Clock size={14} />}>{item.signals.commute_minutes} min</Fact>}
        {work && <Fact icon={<House size={14} />}>{work}</Fact>}
        {salary && <Fact icon={<Euro size={14} />}>{salary}</Fact>}
        {due && <Fact icon={<CalendarClock size={14} />}>{due}</Fact>}
        {item.liveness === 'open' && <Fact icon={<BadgeCheck size={14} className="text-positive" />}>Open</Fact>}
      </div>
      {item.fit_summary && <p className="mt-3 line-clamp-2 text-[13px] text-ink-2">{item.fit_summary}</p>}
      <div className="mt-auto grid grid-cols-2 gap-2 pt-5" onClick={(e) => e.stopPropagation()}>
        <Button tone="secondary" onClick={() => triage.mutate({ id: item.id, triage: 'skipped' })}>Overslaan</Button>
        <Button onClick={() => triage.mutate({ id: item.id, triage: 'saved' })}>Bewaren</Button>
      </div>
    </Card>
  )
}

function Fact({ icon, children }: { icon: React.ReactNode; children: React.ReactNode }) {
  return <span className="flex min-w-0 items-center gap-1.5"><span className="shrink-0 text-ink-3">{icon}</span><span className="truncate">{children}</span></span>
}

function Silent({ items }: { items: Sent[] }) {
  const qc = useQueryClient()
  const close = useMutation({
    mutationFn: (id: string) => post(`applications/${id}/stage`, { stage: 'rejected', note: 'Geen reactie' }),
    onSuccess: () => qc.invalidateQueries(),
  })
  return (
    <Section title="Geen reactie">
      <p className="-mt-1 mb-3 text-[13px] text-ink-3">Vijf weken stil is meestal ook een antwoord. Sluit ze af, dan blijft je overzicht eerlijk.</p>
      <RowList>
        {items.map((item) => (
          <Row key={item.id} item={item} meta={
            <span onClick={(e) => { e.stopPropagation(); close.mutate(item.application_id!) }} role="button" aria-label="Afsluiten: geen reactie"
                  className="shrink-0 rounded-full bg-subtle px-3 py-1.5 text-[13px] font-medium text-ink-2 active:scale-95">
              {Math.floor((daysSince(item.submitted_at) ?? 0) / 7)} wk · Sluiten
            </span>} />
        ))}
      </RowList>
    </Section>
  )
}

function PipelineSummary({ p }: { p: TodayData['pipeline'] }) {
  const parts = [
    { label: 'Klaar', value: p.ready, color: 'var(--color-positive)' },
    { label: 'Bezig', value: p.preparing, color: 'var(--color-accent)' },
    { label: 'Lopend', value: p.active, color: '#7c3aed' },
    { label: 'Afgewezen', value: p.rejected, color: 'var(--color-ink-3)' },
  ]
  const total = parts.reduce((s, x) => s + x.value, 0) || 1
  return (
    <Card className="p-4">
      <div className="grid grid-cols-4 gap-2">
        {parts.map((x) => (
          <div key={x.label}>
            <p className="text-[26px] font-semibold leading-none tabular-nums tracking-tight">{x.value}</p>
            <p className="mt-1.5 flex items-center gap-1.5 text-[12px] text-ink-3"><span className="size-1.5 shrink-0 rounded-full" style={{ background: x.color }} />{x.label}</p>
          </div>
        ))}
      </div>
      <div className="mt-4 flex h-1.5 gap-0.5 overflow-hidden rounded-full bg-subtle">
        {parts.filter((x) => x.value).map((x) => <div key={x.label} style={{ width: `${(x.value / total) * 100}%`, background: x.color }} />)}
      </div>
    </Card>
  )
}

function Status({ health, scanned }: { health?: Health; scanned?: string }) {
  const red = health?.checks.some((c) => c.level === 'red')
  const amber = (health?.checks.length ?? 0) > 0
  return (
    <button onClick={() => go('/dossier/systeem')} className="mx-auto mt-10 flex items-center gap-2 text-[12px] text-ink-3">
      <span className={`size-1.5 rounded-full ${red ? 'bg-negative' : amber ? 'bg-caution' : 'bg-positive'}`} />
      {red || amber ? 'Aandacht nodig' : 'Alles werkt'} · radar {relative(scanned)}
    </button>
  )
}
