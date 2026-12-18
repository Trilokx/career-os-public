import { useEffect, useRef, useState, type ReactNode, type RefObject } from 'react'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { ArrowRight, ArrowUpRight, Bookmark, CalendarClock, ChevronLeft, ChevronRight, Clock, Ellipsis, Globe, Building2, GraduationCap, LayoutGrid, List, Maximize2, PenLine, Search, X } from 'lucide-react'
import {
  anywhereRemote, companyName, daysSince, daysUntil, get, logoUrl, placeLabel, post, STAGE_LABEL, TRACK_COLOR, TRACK_LABEL, TRACK_ORDER, VERDICT_LABEL,
  type Detail, type Item,
} from '../api'
import { Button, Empty, MatchRing, Monogram, Page, Pill, PillTabs, Row, RowList, Segmented, Skeleton, StagePill, TrackTag } from '../ui'
import { go } from '../router'

type Column = 'nieuw' | 'bewaard' | 'voorbereiden' | 'klaar' | 'verstuurd' | 'gesprek' | 'afgewezen' | 'afgerond'
type Card = Item & { submitted_at: string | null; stage_at: string | null; score: number | null }
type Board = { columns: Record<Column, { items: Card[]; total: number }> }

const COLUMNS: { id: Column; label: string; color: string; next?: Column; nextLabel?: string }[] = [
  { id: 'nieuw', label: 'Nieuw', color: '#7c6cff', next: 'bewaard', nextLabel: 'Bewaren' },
  { id: 'bewaard', label: 'Bewaard', color: '#0ea5e9', next: 'voorbereiden', nextLabel: 'Voorbereiden' },
  { id: 'voorbereiden', label: 'Voorbereiden', color: '#f59e0b', next: 'klaar', nextLabel: 'Klaar' },
  { id: 'klaar', label: 'Klaar', color: '#22c55e', next: 'verstuurd', nextLabel: 'Verstuurd' },
  { id: 'verstuurd', label: 'Verstuurd', color: '#a855f7', next: 'gesprek', nextLabel: 'Uitnodiging' },
  { id: 'gesprek', label: 'Gesprek', color: '#ec4899' },
  { id: 'afgewezen', label: 'Afgewezen', color: '#ef4444' },
  { id: 'afgerond', label: 'Gestopt', color: '#71717a' },
]

const store = {
  get: (k: string, fallback: string) => { try { return localStorage.getItem(k) || fallback } catch { return fallback } },
  set: (k: string, v: string) => { try { localStorage.setItem(k, v) } catch { /* private mode */ } },
}

export default function Kansen() {
  const [mode, setMode] = useState<'bord' | 'lijst'>(() => store.get('kansen-mode', 'bord') as 'bord' | 'lijst')
  const choose = (m: 'bord' | 'lijst') => { setMode(m); store.set('kansen-mode', m) }
  return (
    <Page title="Kansen" eyebrow="Van binnengekomen tot afgerond" wide={mode === 'bord'}
          action={<PillTabs value={mode} onChange={choose}
                            options={[{ value: 'bord', label: <LayoutGrid size={17} />, title: 'Bord' }, { value: 'lijst', label: <List size={17} />, title: 'Lijst' }]} />
          }>
      {mode === 'bord' ? <BoardView /> : <ListView />}
    </Page>
  )
}

/* ---------- Bord ---------- */

function useMove() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, to }: { id: string; to: Column }) => post('board/move', { opportunity_id: id, to }),
    // Move the card at once; the server answer (or an error) settles it.
    onMutate: async ({ id, to }) => {
      await qc.cancelQueries({ queryKey: ['board'] })
      const before = qc.getQueryData<Board>(['board'])
      if (before) {
        const next: Board = { columns: { ...before.columns } }
        let card: Card | undefined
        for (const col of Object.keys(next.columns) as Column[]) {
          const found = next.columns[col].items.find((x) => x.id === id)
          if (found) { card = found; next.columns[col] = { items: next.columns[col].items.filter((x) => x.id !== id), total: next.columns[col].total - 1 } }
        }
        if (card) next.columns[to] = { items: [card, ...next.columns[to].items], total: next.columns[to].total + 1 }
        qc.setQueryData(['board'], next)
      }
      return { before }
    },
    onError: (_e, _v, ctx) => ctx?.before && qc.setQueryData(['board'], ctx.before),
    onSettled: () => qc.invalidateQueries(),
  })
}

function BoardView() {
  const board = useQuery({ queryKey: ['board'], queryFn: () => get<Board>('board') })
  const move = useMove()
  const [menu, setMenu] = useState<Card | null>(null)
  const [peek, setPeek] = useState<Card | null>(null)
  const [over, setOver] = useState<Column | null>(null)
  const [undo, setUndo] = useState<{ card: Card; from: Column; label: string } | null>(null)
  const [showSkipped, setShowSkipped] = useState(false)
  const scroller = useRef<HTMLDivElement>(null)
  useEffect(() => { if (!undo) return; const t = setTimeout(() => setUndo(null), 6000); return () => clearTimeout(t) }, [undo])
  if (!board.data) return <Skeleton rows={3} tall />
  const cols = board.data.columns

  /** Every move remembers where the card came from, so one tap can put it back. */
  const send = (card: Card, to: Column) => {
    const from = columnOf(card)
    if (from === to) return
    move.mutate({ id: card.id, to })
    setUndo({ card, from, label: to === 'afgerond' ? (card.stage ? 'Gestopt' : 'Overgeslagen') : `Naar ${COLUMNS.find((c) => c.id === to)!.label}` })
    if (peek?.id === card.id) setPeek(null)
  }

  return (
    <>
      {move.error && <p className="mb-3 rounded-card bg-negative-soft px-4 py-3 text-[13px] text-negative">{String(move.error.message)}</p>}
      <LaneBar cols={cols} scroller={scroller} />
      <div ref={scroller} className="lane-scroll -mx-5 flex snap-x snap-mandatory gap-3 overflow-x-auto scroll-smooth px-5 pb-4 md:-mx-8 md:px-8">
        {COLUMNS.map((col) => (
          <section key={col.id} data-lane={col.id}
                   onDragOver={(e) => { e.preventDefault(); setOver(col.id) }} onDragLeave={() => setOver(null)}
                   onDrop={(e) => {
                     e.preventDefault(); setOver(null)
                     const id = e.dataTransfer.getData('text/plain')
                     const card = Object.values(cols).flatMap((c) => c.items).find((x) => x.id === id)
                     if (card) send(card, col.id)
                   }}
                   className={clsx('flex w-[84vw] max-w-[320px] shrink-0 snap-start flex-col rounded-[22px] p-2 transition-colors md:w-[290px]',
                     over === col.id ? 'bg-accent-soft ring-2 ring-accent/40' : 'bg-subtle ring-1 ring-line/70')}>
            <header className="flex items-center gap-2 px-2 pb-2.5 pt-1.5">
              <span className="size-2 rounded-full" style={{ background: col.color }} />
              <h2 className="text-[14px] font-semibold">{col.label}</h2>
              <span className="ml-auto rounded-full bg-surface px-2 py-0.5 text-[12px] font-medium tabular-nums text-ink-3 shadow-card">{cols[col.id].total}</span>
            </header>
            {col.id === 'nieuw' && cols.nieuw.total > 0 && <p className="-mt-1 px-2 pb-2 text-[11px] text-ink-3">Hoogste score bovenaan · bewaar of sla over</p>}
            <div className="space-y-2">
              {(() => {
                const card = (c: Card) => (
                  <BoardCard key={c.id} card={c} column={col} onOpen={() => setPeek(c)} onMenu={() => setMenu(c)}
                             onSkip={col.id === 'nieuw' || col.id === 'bewaard' ? () => send(c, 'afgerond') : undefined}
                             onReject={col.id === 'verstuurd' || col.id === 'gesprek' ? () => send(c, 'afgewezen') : undefined}
                             onNext={col.next ? () => send(c, col.next!) : undefined} />
                )
                const items = cols[col.id].items
                // In Nieuw, what the AI advises against folds away so the cards worth your time come first.
                const skipped = col.id === 'nieuw' ? items.filter((c) => c.verdict === 'skip') : []
                const shown = col.id === 'nieuw' ? items.filter((c) => c.verdict !== 'skip') : items
                return (
                  <>
                    {shown.map(card)}
                    {col.id === 'nieuw' && shown.length === 0 && skipped.length > 0 && (
                      <p className="px-2 py-4 text-center text-[13px] text-ink-3">Niets nieuws dat de AI aanraadt</p>
                    )}
                    {skipped.length > 0 && (
                      <button onClick={() => setShowSkipped((v) => !v)}
                              className="flex w-full items-center gap-2 rounded-[14px] px-3 py-2.5 text-left text-[13px] font-medium text-ink-2 transition hover:bg-surface hover:text-ink">
                        <ChevronRight size={15} className={clsx('transition-transform', showSkipped && 'rotate-90')} />
                        Afgeraden door AI
                        <span className="ml-auto tabular-nums text-ink-3">{skipped.length}</span>
                      </button>
                    )}
                    {showSkipped && <div className="space-y-2 opacity-80">{skipped.map(card)}</div>}
                    {items.length === 0 && <p className="px-2 py-6 text-center text-[13px] text-ink-3">Leeg</p>}
                  </>
                )
              })()}
            </div>
          </section>
        ))}
      </div>
      {menu && <MoveSheet card={menu} onClose={() => setMenu(null)} onMove={(to) => { send(menu, to); setMenu(null) }} />}
      {peek && <Peek card={peek} onClose={() => setPeek(null)} onMove={(to) => send(peek, to)} />}
      {undo && (
        <div className="glass fixed inset-x-4 bottom-[calc(84px+env(safe-area-inset-bottom))] z-40 mx-auto flex max-w-md items-center gap-3 rounded-[18px] py-2 pl-4 pr-2 shadow-lift md:bottom-6">
          <span className="min-w-0 flex-1 truncate text-[14px]"><span className="font-semibold">{undo.label}</span> · {undo.card.title}</span>
          {!(undo.from !== 'nieuw' && undo.from !== 'bewaard' && undo.card.stage == null) && (
            <button onClick={() => { move.mutate({ id: undo.card.id, to: undo.from }); setUndo(null) }}
                    className="h-9 shrink-0 rounded-full bg-ink px-3.5 text-[13px] font-semibold text-canvas">Ongedaan maken</button>
          )}
        </div>
      )}
    </>
  )
}

/** Jump to any lane, see every count at once, and page left or right; a board wider than the screen needs a map. */
function LaneBar({ cols, scroller }: { cols: Board['columns']; scroller: RefObject<HTMLDivElement | null> }) {
  const jump = (id: Column) => {
    const el = scroller.current?.querySelector<HTMLElement>(`[data-lane="${id}"]`)
    if (el && scroller.current) scroller.current.scrollTo({ left: el.offsetLeft - scroller.current.offsetLeft - 8, behavior: 'smooth' })
  }
  const page = (dir: 1 | -1) => scroller.current?.scrollBy({ left: dir * scroller.current.clientWidth * 0.8, behavior: 'smooth' })
  return (
    <div className="mb-3 flex items-center gap-2">
      <button onClick={() => page(-1)} aria-label="Naar links" className="hidden size-9 shrink-0 place-items-center rounded-full bg-surface text-ink-2 shadow-card transition hover:-translate-x-0.5 hover:text-ink md:grid"><ChevronLeft size={18} /></button>
      <div className="no-scrollbar -mx-5 -my-1.5 flex min-w-0 flex-1 gap-1.5 overflow-x-auto px-5 py-1.5 md:mx-0 md:px-1">
        {COLUMNS.map((c) => (
          <button key={c.id} onClick={() => jump(c.id)}
                  className="flex shrink-0 items-center gap-1.5 rounded-full bg-surface px-3 py-1.5 text-[13px] font-medium text-ink-2 shadow-card transition hover:-translate-y-px hover:text-ink">
            <span className="size-1.5 rounded-full" style={{ background: c.color }} />{c.label}
            <span className="tabular-nums text-ink-3">{cols[c.id].total}</span>
          </button>
        ))}
      </div>
      <button onClick={() => page(1)} aria-label="Naar rechts" className="hidden size-9 shrink-0 place-items-center rounded-full bg-surface text-ink-2 shadow-card transition hover:translate-x-0.5 hover:text-ink md:grid"><ChevronRight size={18} /></button>
    </div>
  )
}

function BoardCard({ card, column, onOpen, onNext, onSkip, onReject, onMenu }: {
  card: Card; column: (typeof COLUMNS)[number]; onOpen: () => void; onNext?: () => void; onSkip?: () => void; onReject?: () => void; onMenu: () => void
}) {
  const due = daysUntil(card.closes_at)
  const triaging = column.id === 'nieuw' || column.id === 'bewaard'
  return (
    <article draggable onDragStart={(e) => e.dataTransfer.setData('text/plain', card.id)} onClick={onOpen}
             className="cursor-pointer rounded-[16px] bg-surface p-3 shadow-card transition-all duration-200 hover:-translate-y-0.5 hover:shadow-lift active:scale-[0.98]">
      <div className="flex items-start gap-3">
        <Monogram name={card.company} size={34} logo={logoUrl(card)} />
        <div className="min-w-0 flex-1">
          <p className="line-clamp-2 text-[14px] font-semibold leading-snug">{card.title}</p>
          <p className="mt-0.5 truncate text-[12px] text-ink-3">{companyName(card.company)}</p>
        </div>
        {triaging && <MatchRing item={card} size={34} />}
      </div>

      <div className="mt-2.5 flex flex-wrap items-center gap-x-2.5 gap-y-1.5">
        <TrackTag track={card.track} />
        {column.id === 'nieuw' && card.first_seen_at && (daysSince(card.first_seen_at) ?? 99) < 1 && <span className="rounded-full bg-accent-soft px-1.5 py-px text-[11px] font-semibold text-accent">vandaag</span>}
        {anywhereRemote(card.signals) && <Meta icon={<Globe size={12} />} tone="text-accent">Overal remote</Meta>}
        {column.id === 'verstuurd' && card.submitted_at && <Meta icon={<Clock size={12} />}>{daysSince(card.submitted_at)} d geleden</Meta>}
        {(column.id === 'afgerond' || column.id === 'afgewezen') && card.stage && <span className="text-[12px] text-ink-3">{STAGE_LABEL[card.stage]}</span>}
        {!['verstuurd', 'afgewezen', 'afgerond'].includes(column.id) && due != null && due >= 0 &&
          <Meta icon={<CalendarClock size={12} />} tone={due <= 7 ? 'text-caution' : undefined}>{due === 0 ? 'sluit vandaag' : `nog ${due} d`}</Meta>}
        {triaging && card.signals?.commute_minutes != null && <Meta icon={<Clock size={12} />}>{card.signals.commute_minutes} min</Meta>}
      </div>

      <div className="mt-3 flex items-center gap-1.5" onClick={(e) => e.stopPropagation()}>
        {onSkip && <Button size="sm" tone="outline" onClick={onSkip}><X size={14} />Overslaan</Button>}
        {onReject && <Button size="sm" tone="outline" onClick={onReject}><X size={14} />Afgewezen</Button>}
        {onNext && (
          <Button size="sm" tone={column.id === 'nieuw' ? 'accent' : 'primary'} onClick={onNext}>
            {column.id === 'nieuw' ? <Bookmark size={14} /> : null}{column.nextLabel}{column.id === 'nieuw' ? null : <ArrowRight size={13} />}
          </Button>
        )}
        <button onClick={onMenu} aria-label="Verplaatsen naar" className="ml-auto grid size-9 place-items-center rounded-full text-ink-3 hover:bg-subtle active:scale-95"><Ellipsis size={16} /></button>
      </div>
    </article>
  )
}

function Meta({ icon, children, tone }: { icon: ReactNode; children: ReactNode; tone?: string }) {
  return <span className={clsx('flex items-center gap-1 text-[12px]', tone ?? 'text-ink-3')}>{icon}{children}</span>
}

/** Peek: the essentials of a vacancy without leaving the board. */
function Peek({ card, onClose, onMove }: { card: Card; onClose: () => void; onMove: (to: Column) => void }) {
  const detail = useQuery({ queryKey: ['opportunity', card.id], queryFn: () => get<Detail>(`opportunities/${card.id}`) })
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose(); window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k) }, [onClose])
  const d = detail.data
  const fit = d?.assessments[0]?.report
  const column = COLUMNS.find((c) => c.id === columnOf(card))!
  const o = d?.opportunity
  const due = daysUntil(card.closes_at)
  const letter = d?.documents.find((x) => x.kind === 'letter')

  return (
    <div className="fixed inset-0 z-50 flex items-end bg-black/40 backdrop-blur-[2px] md:items-stretch md:justify-end" onClick={onClose}>
      <aside onClick={(e) => e.stopPropagation()}
             className="peek-in flex max-h-[88dvh] w-full flex-col overflow-hidden rounded-t-[28px] bg-canvas shadow-lift md:max-h-none md:w-[520px] md:rounded-none md:rounded-l-[28px]">
        <header className="flex items-center gap-2 border-b border-line px-5 py-3">
          <span className="size-2 rounded-full" style={{ background: column.color }} />
          <span className="text-[13px] font-medium text-ink-2">{column.label}</span>
          <button onClick={() => go(`/kans/${card.id}`)} className="ml-auto flex h-9 items-center gap-1.5 rounded-full bg-subtle px-3.5 text-[13px] font-semibold">
            <Maximize2 size={14} />Volledige pagina
          </button>
          <button onClick={onClose} aria-label="Sluiten" className="grid size-9 place-items-center rounded-full bg-subtle text-ink-2"><X size={16} /></button>
        </header>

        <div className="min-h-0 flex-1 overflow-y-auto px-5 pb-6 pt-5">
          <div className="flex items-center gap-3">
            <Monogram name={card.company} size={48} logo={logoUrl(card)} />
            <div className="min-w-0 flex-1">
              <p className="truncate text-[14px] font-medium">{companyName(card.company)}</p>
              <p className="truncate text-[12px] text-ink-3">{placeLabel(card.location) || 'Locatie onbekend'}</p>
            </div>
            <MatchRing item={{ fit_score: fit?.fit_score ?? card.fit_score, radar_score: card.radar_score }} size={46} />
          </div>
          <h2 className="mt-4 text-[22px] font-semibold leading-tight tracking-tight">{card.title}</h2>
          <div className="mt-3 flex flex-wrap gap-1.5">
            <TrackTag track={card.track} />
            {fit && <Pill tone={fit.verdict === 'apply' ? 'positive' : fit.verdict === 'stretch' ? 'caution' : 'negative'}>{VERDICT_LABEL[fit.verdict]}</Pill>}
            {card.signals?.commute_minutes != null && <Pill icon={<Clock size={12} />}>{card.signals.commute_minutes} min</Pill>}
            {due != null && due >= 0 && <Pill tone={due <= 7 ? 'caution' : 'neutral'} icon={<CalendarClock size={12} />}>nog {due} d</Pill>}
            {letter && <Pill tone="accent" icon={<PenLine size={12} />}>Brief · {letter.status === 'approved' ? 'goedgekeurd' : 'concept'}</Pill>}
          </div>

          {!d ? <div className="mt-6"><Skeleton rows={2} /></div> : (
            <>
              {fit ? (
                <div className="mt-5 rounded-card bg-surface p-4 shadow-card">
                  <p className="text-[14px] leading-relaxed">{fit.summary}</p>
                  {fit.about_role?.length ? (
                    <>
                      <p className="mt-4 text-[12px] font-semibold uppercase tracking-wide text-ink-3">Wat je gaat doen</p>
                      <ul className="mt-2 space-y-1.5">{fit.about_role.slice(0, 4).map((x, i) => <li key={i} className="flex gap-2 text-[13px] leading-snug"><span className="mt-[7px] size-1 shrink-0 rounded-full bg-ink-3" />{x}</li>)}</ul>
                    </>
                  ) : null}
                  {fit.risks?.length ? (
                    <>
                      <p className="mt-4 text-[12px] font-semibold uppercase tracking-wide text-ink-3">Let op</p>
                      <ul className="mt-2 space-y-1.5">{fit.risks.slice(0, 3).map((x, i) => <li key={i} className="flex gap-2 text-[13px] leading-snug text-ink-2"><span className="mt-[7px] size-1 shrink-0 rounded-full bg-caution" />{x}</li>)}</ul>
                    </>
                  ) : null}
                </div>
              ) : <p className="mt-5 rounded-card bg-surface p-4 text-[13px] text-ink-3 shadow-card">De AI beoordeelt deze vacature binnenkort; open de volledige pagina om het nu te doen.</p>}
              {o?.url && <a href={o.apply_url || o.url} target="_blank" rel="noreferrer noopener" className="mt-3 flex items-center gap-1.5 text-[13px] font-medium text-accent"><ArrowUpRight size={14} />Vacature bij de werkgever</a>}
            </>
          )}
        </div>

        <footer className="flex gap-2 border-t border-line px-5 pb-[calc(0.875rem+env(safe-area-inset-bottom))] pt-3.5">
          {(column.id === 'nieuw' || column.id === 'bewaard') && <Button tone="outline" onClick={() => onMove('afgerond')}><X size={16} />Overslaan</Button>}
          {(column.id === 'verstuurd' || column.id === 'gesprek') && <Button tone="outline" onClick={() => onMove('afgewezen')}><X size={16} />Afgewezen</Button>}
          {column.next && (
            <Button full tone={column.id === 'nieuw' ? 'accent' : 'primary'} onClick={() => onMove(column.next!)}>
              {column.id === 'nieuw' && <Bookmark size={16} />}{column.nextLabel}{column.id !== 'nieuw' && <ArrowRight size={15} />}
            </Button>
          )}
        </footer>
      </aside>
    </div>
  )
}

function MoveSheet({ card, onClose, onMove }: { card: Card; onClose: () => void; onMove: (to: Column) => void }) {
  const current = COLUMNS.find((c) => c.id === columnOf(card))?.id
  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-black/50 backdrop-blur-sm md:items-center" onClick={onClose}>
      <div className="w-full max-w-md rounded-t-[28px] bg-surface p-5 pb-[calc(1.25rem+env(safe-area-inset-bottom))] shadow-lift md:rounded-[28px]" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start gap-3">
          <Monogram name={card.company} size={40} logo={logoUrl(card)} />
          <div className="min-w-0 flex-1"><p className="text-[15px] font-semibold leading-snug">{card.title}</p><p className="text-[13px] text-ink-3">{companyName(card.company)}</p></div>
          <button onClick={onClose} aria-label="Sluiten" className="grid size-9 place-items-center rounded-full bg-subtle text-ink-2"><X size={16} /></button>
        </div>
        <p className="mb-2 mt-5 text-[12px] font-medium uppercase tracking-wide text-ink-3">Verplaats naar</p>
        <div className="grid grid-cols-2 gap-2">
          {COLUMNS.map((c) => (
            <button key={c.id} disabled={c.id === current} onClick={() => onMove(c.id)}
                    className="flex items-center gap-2 rounded-[14px] bg-subtle px-3.5 py-3 text-left text-[14px] font-medium disabled:opacity-40">
              <span className="size-2 rounded-full" style={{ background: c.color }} />{c.label}{c.id === current && <span className="ml-auto text-[11px] text-ink-3">nu</span>}
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}

function columnOf(card: Card): Column {
  if (!card.stage) return card.triage === 'saved' ? 'bewaard' : 'nieuw'
  return ({ interested: 'voorbereiden', preparing: 'voorbereiden', ready: 'klaar', submitted: 'verstuurd', in_process: 'gesprek', offer: 'gesprek',
            accepted: 'gesprek', rejected: 'afgewezen' } as Record<string, Column>)[card.stage] ?? 'afgerond'
}

/* ---------- Lijst ---------- */

const VIEWS = [
  { value: 'current', label: 'Nieuw' }, { value: 'saved', label: 'Bewaard' }, { value: 'applications', label: 'Sollicitaties' }, { value: 'all', label: 'Alles' },
] as const
type View = (typeof VIEWS)[number]['value']
const PAGE = 30

function ListView() {
  const [view, setView] = useState<View>(() => store.get('kansen-view', 'current') as View)
  const [sort, setSort] = useState<'score' | 'deadline' | 'default'>(() => store.get('kansen-sort', 'score') as 'score')
  const [track, setTrack] = useState('')
  const [anywhere, setAnywhere] = useState(false)
  const [regionOn, setRegionOn] = useState(false)
  const [routes, setRoutes] = useState<string[]>([])
  const [training, setTraining] = useState(false)
  const [minScore, setMinScore] = useState(0)
  const [q, setQ] = useState('')
  const [page, setPage] = useState(0)
  const list = useQuery({
    queryKey: ['opportunities', view, q, page, sort, track, anywhere, regionOn, routes, training, minScore],
    queryFn: () => get<{ items: Item[]; total: number }>(`opportunities?view=${view}&q=${encodeURIComponent(q)}&limit=${PAGE}&offset=${page * PAGE}&sort=${sort}&track=${track}${anywhere ? '&anywhere=true' : ''}${regionOn ? '&region=true' : ''}${routes.length ? `&route=${routes.join(',')}` : ''}${training ? '&training=true' : ''}${minScore ? `&min_score=${minScore}` : ''}`),
    placeholderData: keepPreviousData,
  })
  const reset = () => setPage(0)

  return (
    <>
      <div className="space-y-3">
        <Segmented value={view} options={[...VIEWS]} onChange={(v) => { setView(v); store.set('kansen-view', v); reset() }} />
        <label className="flex h-11 items-center gap-2.5 rounded-full bg-surface px-4 text-[15px] shadow-card">
          <Search size={17} className="text-ink-3" />
          <input value={q} onChange={(e) => { setQ(e.target.value); reset() }} placeholder="Zoek op functie, werkgever of plaats" className="w-full bg-transparent outline-none placeholder:text-ink-3" />
        </label>
        <div className="no-scrollbar -mx-5 -my-1.5 flex gap-1.5 overflow-x-auto px-5 py-1.5 md:mx-0 md:px-1">
          {(['score', 'deadline', 'default'] as const).map((s) => (
            <Chip key={s} on={sort === s} onClick={() => { setSort(s); store.set('kansen-sort', s); reset() }}>
              {{ score: 'Hoogste score', deadline: 'Deadline', default: 'Nieuwste' }[s]}
            </Chip>
          ))}
          <span className="mx-1 w-px shrink-0 bg-line" />
          <Chip on={anywhere} onClick={() => { setAnywhere((x) => !x); reset() }}><Globe size={13} />Overal remote</Chip>
          <Chip on={regionOn} onClick={() => { setRegionOn((x) => !x); reset() }}><Building2 size={13} />Doelregio</Chip>
          {(['emea', 'asia'] as const).map((r) => (
            <Chip key={r} on={routes.includes(r)} onClick={() => { setRoutes((x) => x.includes(r) ? x.filter((y) => y !== r) : [...x, r]); reset() }}>
              {{ emea: 'Remote EMEA', asia: 'Remote Azië' }[r]}
            </Chip>
          ))}
          <Chip on={training} onClick={() => { setTraining((x) => !x); reset() }}><GraduationCap size={13} />Opleiding</Chip>
          <Chip on={minScore === 70} onClick={() => { setMinScore((x) => x === 70 ? 0 : 70); reset() }}>Score 70+</Chip>
          <span className="mx-1 w-px shrink-0 bg-line" />
          <Chip on={!track} onClick={() => { setTrack(''); reset() }}>Alle richtingen</Chip>
          {TRACK_ORDER.map((t) => (
            <Chip key={t} on={track === t} onClick={() => { setTrack(t); reset() }}>
              <span className="size-1.5 rounded-full" style={{ background: TRACK_COLOR[t] }} />{TRACK_LABEL[t]}
            </Chip>
          ))}
        </div>
      </div>

      <div className="mt-4">
        {!list.data ? <Skeleton rows={6} /> : list.data.items.length === 0 ? <Empty title="Niets gevonden" /> : (
          <>
            <p className="mb-2 px-1 text-[12px] text-ink-3">{list.data.total.toLocaleString('nl-NL')} resultaten</p>
            <RowList>
              {list.data.items.map((item) => (
                <Row key={item.id} item={item} meta={
                  <span className="flex shrink-0 items-center gap-2">
                    <span className="hidden sm:inline"><TrackTag track={item.track} /></span>
                    {item.stage ? <StagePill stage={item.stage} /> : <MatchRing item={item} size={36} />}
                  </span>
                } />
              ))}
            </RowList>
            {list.data.total > PAGE && (
              <div className="mt-5 flex items-center justify-between text-[15px] font-medium">
                <button disabled={page === 0} onClick={() => setPage(page - 1)} className="text-accent disabled:opacity-30">Vorige</button>
                <span className="text-[13px] tabular-nums text-ink-3">{page * PAGE + 1}–{Math.min((page + 1) * PAGE, list.data.total)}</span>
                <button disabled={(page + 1) * PAGE >= list.data.total} onClick={() => setPage(page + 1)} className="text-accent disabled:opacity-30">Volgende</button>
              </div>
            )}
          </>
        )}
      </div>
    </>
  )
}

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button onClick={onClick} className={clsx('flex shrink-0 items-center gap-1.5 rounded-full px-3.5 py-2 text-[13px] font-medium transition-all duration-200',
      on ? 'bg-ink text-canvas' : 'bg-surface text-ink-2 shadow-card hover:-translate-y-px hover:text-ink hover:shadow-lift')}>{children}</button>
  )
}
