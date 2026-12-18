import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { ArrowUpRight, BadgeCheck, Bookmark, BookmarkCheck, CalendarClock, Check, ChevronLeft, CircleHelp, Clock, Contrast, Euro, Globe, House, Sparkles, X } from 'lucide-react'
import {
  companyName, daysUntil, eventLabel, get, logoUrl, placeLabel, post, relative, salaryLabel, shortDate, workLabel, ROUTE_LABEL,
  NEXT_STAGES, STAGE_ACTION, STAGE_LABEL, VERDICT_LABEL, type Detail as DetailData, type Requirement, type Stage,
} from '../api'
import { Button, Card, MatchRing, Monogram, Pill, RouteChip, Section, Skeleton, StagePill, Tile, useTriage } from '../ui'
import { AboutRole, LetterSection, VacancyText } from './DetailParts'
import { MissionCard, PackageSection } from './Mission'

export default function Detail({ id }: { id: string }) {
  const qc = useQueryClient()
  const detail = useQuery({ queryKey: ['opportunity', id], queryFn: () => get<DetailData>(`opportunities/${id}`) })
  const triage = useTriage()
  const refresh = () => qc.invalidateQueries()
  const start = useMutation({ mutationFn: () => post(`opportunities/${id}/application`, { stage: 'preparing' }), onSuccess: refresh })
  const stage = useMutation({ mutationFn: (to: Stage) => post(`applications/${detail.data!.application!.id}/stage`, { stage: to }), onSuccess: refresh })
  const assess = useMutation({ mutationFn: () => post(`opportunities/${id}/assess`), onSuccess: refresh })

  if (!detail.data) return <div className="mx-auto max-w-2xl px-5 pt-16"><Skeleton rows={3} tall /></div>
  const { opportunity: o, application: a, assessments, documents, events } = detail.data
  const fit = assessments[0]?.report
  const link = o.apply_url || o.url
  const due = daysUntil(o.closes_at)
  const next = a ? NEXT_STAGES[a.stage] : []

  const tiles = (
    <div className="grid grid-cols-2 gap-2">
      {o.signals?.mission_route
        ? <Tile icon={<Globe size={18} />} label="Route naar de doelregio" value={ROUTE_LABEL[o.signals.mission_route]}
                tone={o.signals.mission_route === 'anywhere' || o.signals.mission_route === 'region_remote' ? 'positive' : undefined} />
        : <Tile icon={<Clock size={18} />} label="Reistijd" value={o.signals?.commute_minutes != null ? `${o.signals.commute_minutes} min` : '—'} />}
      <Tile icon={<House size={18} />} label="Werkwijze" value={workLabel(o.signals) ?? 'Niet vermeld'} />
      <Tile icon={<Euro size={18} />} label="Salaris per maand" value={salaryLabel(o.signals) ?? 'Niet vermeld'} />
      <Tile icon={<CalendarClock size={18} />} label="Sluit" tone={due != null && due <= 5 ? 'caution' : undefined}
            value={due == null ? 'Onbekend' : due < 0 ? 'Verlopen' : due === 0 ? 'Vandaag' : `${shortDate(o.closes_at)} · ${due} d`} />
    </div>
  )
  const triageButtons = !a && (
    <div className="flex gap-2">
      {o.triage !== 'saved' && <Button tone="accent" onClick={() => triage.mutate({ id, triage: 'saved' })}><Bookmark size={16} />Bewaren</Button>}
      {o.triage !== 'skipped' && <Button tone="outline" onClick={() => triage.mutate({ id, triage: 'skipped' })}><X size={16} />Overslaan</Button>}
      {o.triage === 'saved' && <span className="inline-flex h-12 items-center gap-1.5 px-2 text-[14px] font-medium text-accent"><BookmarkCheck size={16} />Bewaard</span>}
    </div>
  )
  const actions = (
    <>
      <div className="flex gap-2">
        {!a && <Button full onClick={() => start.mutate()} disabled={start.isPending || o.liveness === 'closed'}>Voorbereiden</Button>}
        {a && next.length > 0 && <Button full onClick={() => stage.mutate(next[0])} disabled={stage.isPending}>{STAGE_ACTION[next[0]] ?? STAGE_LABEL[next[0]]}</Button>}
        {a && next.slice(1).filter((to) => to !== 'withdrawn').slice(0, 1).map((to) => <Button key={to} tone="secondary" onClick={() => stage.mutate(to)} disabled={stage.isPending}>{STAGE_ACTION[to] ?? STAGE_LABEL[to]}</Button>)}
        {!a && link && <Button tone="secondary" href={link}>Vacature</Button>}
      </div>
      {(stage.error || start.error) && <p className="mt-2 text-[13px] text-negative">{String((stage.error || start.error)?.message)}</p>}
    </>
  )
  const timeline = (
    <Section title="Tijdlijn">
      <Card className="p-4">
        <NoteBox id={id} />
        <ol className="mt-4 space-y-4">
          {events.map((e) => (
            <li key={e.id} className="relative flex gap-3">
              <span className={clsx('mt-1.5 size-2 shrink-0 rounded-full', e.actor === 'user' ? 'bg-ink' : e.actor === 'ai' ? 'bg-accent' : 'bg-ink-3')} />
              <div className="min-w-0">
                <p className="text-[14px]">{eventLabel(e)}</p>
                <p className="text-[12px] text-ink-3">{relative(e.occurred_at)}</p>
              </div>
            </li>
          ))}
          {o.last_seen_at && (
            <li className="flex gap-3"><span className="mt-1.5 size-2 shrink-0 rounded-full bg-line" />
              <p className="text-[13px] text-ink-3">Laatst gezien door de radar {relative(o.last_seen_at)}</p></li>
          )}
        </ol>
      </Card>
      {next.includes('withdrawn') && (
        <button onClick={() => { if (confirm('Sollicitatie intrekken?')) stage.mutate('withdrawn') }}
                className="mx-auto mt-6 block text-[13px] text-ink-3 underline-offset-4 hover:underline">Sollicitatie intrekken</button>
      )}
    </Section>
  )

  const aiPanel = (
    <>
      <Section title="Fit">
        {fit ? <FitCard fit={fit} when={assessments[0].created_at} /> : (
          <Card className="flex items-center gap-4 p-4">
            <span className="grid size-10 shrink-0 place-items-center rounded-full bg-accent-soft text-accent"><Sparkles size={18} /></span>
            <p className="min-w-0 flex-1 text-[14px] text-ink-2">{assess.error ? String(assess.error.message) : 'Laat AI je profiel naast de eisen leggen.'}</p>
            <Button tone="secondary" onClick={() => assess.mutate()} disabled={assess.isPending}>{assess.isPending ? 'Bezig' : 'Beoordeel'}</Button>
          </Card>
        )}
      </Section>
      <MissionCard signals={o.signals} parts={(o as typeof o & { ranking?: Record<string, number> }).ranking} />
      {(o.liveness !== 'closed' || documents.length > 0) && <PackageSection opportunityId={id} documents={documents} />}
      {(o.liveness !== 'closed' || documents.length > 0) && <LetterSection opportunityId={id} letters={documents.filter((d) => d.kind === 'letter')} />}
    </>
  )

  return (
    <>
    <div className="rise mx-auto w-full max-w-2xl px-5 pb-48 pt-[max(1rem,env(safe-area-inset-top))] md:px-8 md:pt-8 lg:max-w-6xl lg:pb-16">
      <div className="flex items-center justify-between">
        <button onClick={() => history.length > 1 ? history.back() : (location.hash = '/')} aria-label="Terug"
                className="grid size-10 place-items-center rounded-full bg-subtle text-ink-2 active:scale-95"><ChevronLeft size={20} /></button>
        {link && <a href={link} target="_blank" rel="noreferrer noopener" aria-label="Vacature openen"
                    className="grid size-10 place-items-center rounded-full bg-subtle text-ink-2 active:scale-95"><ArrowUpRight size={18} /></a>}
      </div>

      {/* Desktop: the story on the left, facts, actions and timeline on the right. Phone: one column. */}
      <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_400px] lg:items-start lg:gap-10">
        <div className="min-w-0">
          <div className="mt-6 flex items-center gap-3">
            <Monogram name={o.company} size={52} logo={logoUrl(o)} />
            <div className="min-w-0">
              <p className="truncate text-[15px] font-medium">{companyName(o.company)}</p>
              <p className="truncate text-[13px] text-ink-3">{placeLabel(o.location) || 'Locatie onbekend'}</p>
            </div>
            <div className="ml-auto"><MatchRing item={{ fit_score: fit?.fit_score ?? null, radar_score: o.radar_score }} size={52} /></div>
          </div>
          <h1 className="mt-5 text-[26px] font-semibold leading-tight tracking-tight lg:text-[32px]">{o.title}</h1>
          <div className="mt-3 flex flex-wrap gap-1.5">
            {o.liveness === 'open' && <Pill tone="positive" icon={<BadgeCheck size={13} />}>Open · gecontroleerd {relative(o.verified_at)}</Pill>}
            {o.liveness === 'closed' && <Pill tone="negative">Gesloten</Pill>}
            <RouteChip signals={o.signals} />
            <StagePill stage={a?.stage ?? null} />
            {fit && <Pill tone={fit.verdict === 'apply' ? 'positive' : fit.verdict === 'stretch' ? 'caution' : 'negative'}>{VERDICT_LABEL[fit.verdict]}</Pill>}
          </div>

          <div className="mt-6 lg:hidden">{tiles}</div>
          {triageButtons && <div className="mt-4 lg:hidden">{triageButtons}</div>}

          {fit && <AboutRole fit={fit} />}

          {/* The vacancy itself is the main read; fit and letter sit beside it on desktop and after it on the phone. */}
          {o.description && <VacancyText text={o.description} />}

          <div className="lg:hidden">{aiPanel}</div>
          <div className="lg:hidden">{timeline}</div>
        </div>

        <aside className="hidden min-w-0 lg:mt-6 lg:block">
          {tiles}
          <div className="mt-4">{actions}</div>
          {triageButtons && <div className="mt-2">{triageButtons}</div>}
          {aiPanel}
          {timeline}
        </aside>
      </div>
    </div>

      {/* Outside the animated container: a transformed ancestor would pin this bar to the page instead of the screen. */}
      <div className="glass fixed inset-x-4 bottom-[calc(80px+env(safe-area-inset-bottom))] z-20 rounded-[24px] p-2 shadow-lift md:bottom-6 lg:hidden">
        {actions}
      </div>
    </>
  )
}

function FitCard({ fit, when }: { fit: NonNullable<DetailData['assessments'][number]['report']>; when: string }) {
  return (
    <Card className="p-4">
      {(() => {
        // The score is the AI's overall judgement; the tally shows what it is built on, so a 3/5 full of "deels" makes sense.
        const n = (s: Requirement['status']) => fit.requirements.filter((r) => r.status === s).length
        const parts = [[n('met'), 'voldaan'], [n('partial'), 'deels'], [n('missing'), 'ontbreekt'], [n('unclear'), 'onduidelijk']] as const
        return (
          <div className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-1">
            <Pill tone={fit.verdict === 'apply' ? 'positive' : fit.verdict === 'stretch' ? 'caution' : 'negative'}>
              {VERDICT_LABEL[fit.verdict]} · {fit.fit_score}/5
            </Pill>
            <span className="text-[12px] text-ink-3">{parts.filter(([count]) => count > 0).map(([count, label]) => `${count} ${label}`).join(' · ')}</span>
          </div>
        )
      })()}
      <p className="text-[15px] leading-relaxed">{fit.summary}</p>
      <ul className="mt-4 space-y-2.5">{fit.requirements.map((r, i) => <RequirementRow key={i} r={r} />)}</ul>
      {fit.check_before_applying.length > 0 && (
        <div className="mt-4 rounded-[14px] bg-subtle p-3">
          <p className="text-[12px] font-medium text-ink-3">Eerst checken</p>
          <ul className="mt-1 space-y-1 text-[14px]">{fit.check_before_applying.map((x, i) => <li key={i}>{x}</li>)}</ul>
        </div>
      )}
      <p className="mt-3 text-[12px] text-ink-3">AI-beoordeling · {relative(when)}</p>
    </Card>
  )
}

function RequirementRow({ r }: { r: Requirement }) {
  const icon = { met: <Check size={13} strokeWidth={3} />, partial: <Contrast size={13} strokeWidth={2.5} />, missing: <X size={13} strokeWidth={3} />, unclear: <CircleHelp size={13} /> }[r.status]
  const tone = { met: 'text-positive bg-positive-soft', partial: 'text-caution bg-caution-soft', missing: 'text-negative bg-negative-soft', unclear: 'text-ink-3 bg-subtle' }[r.status]
  return (
    <li className="flex gap-3">
      <span className={clsx('mt-0.5 grid size-5 shrink-0 place-items-center rounded-full', tone)}>{icon}</span>
      <span className="min-w-0 text-[14px]"><span className={r.essential ? 'font-medium' : ''}>{r.requirement}</span>
        {r.evidence && <span className="block text-[13px] text-ink-3">{r.evidence}</span>}</span>
    </li>
  )
}

function NoteBox({ id }: { id: string }) {
  const qc = useQueryClient()
  const [text, setText] = useState('')
  const save = useMutation({
    mutationFn: () => post(`opportunities/${id}/note`, { text }),
    onSuccess: () => { setText(''); qc.invalidateQueries({ queryKey: ['opportunity', id] }) },
  })
  return (
    <form className="flex items-center gap-2 rounded-full bg-subtle py-1 pl-4 pr-1" onSubmit={(e) => { e.preventDefault(); if (text.trim()) save.mutate() }}>
      <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Notitie toevoegen"
             className="h-9 min-w-0 flex-1 bg-transparent text-[14px] outline-none placeholder:text-ink-3" />
      {text.trim() && <button type="submit" disabled={save.isPending} className="h-9 rounded-full bg-ink px-4 text-[13px] font-semibold text-canvas">Opslaan</button>}
    </form>
  )
}
