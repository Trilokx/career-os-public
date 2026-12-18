import { useEffect, useState, type ReactNode } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { Check, ChevronDown, Copy, FileText, Gift, PenLine, RefreshCw, Sparkles, Target, TriangleAlert, Wand2, X } from 'lucide-react'
import { post, relative, type Doc, type FitReport } from '../api'
import { Button, Card, Pill, Section } from '../ui'

/* ---------- what the job is, from the AI report ---------- */

export function AboutRole({ fit }: { fit: FitReport }) {
  if (!fit.about_role?.length && !fit.offer?.length) return null
  return (
    <Section title="In het kort">
      <div className={clsx('grid gap-2.5', fit.about_role?.length && fit.offer?.length && 'md:grid-cols-2')}>
        {fit.about_role?.length ? <BulletCard icon={<Target size={16} />} title="Wat je gaat doen" items={fit.about_role} /> : null}
        {fit.offer?.length ? <BulletCard icon={<Gift size={16} />} title="Wat ze bieden" items={fit.offer} /> : null}
      </div>
    </Section>
  )
}

function BulletCard({ icon, title, items }: { icon: ReactNode; title: string; items: string[] }) {
  return (
    <Card className="p-4">
      <p className="flex items-center gap-2 text-[13px] font-semibold text-ink-2"><span className="text-accent">{icon}</span>{title}</p>
      <ul className="mt-3 space-y-2">
        {items.map((x, i) => (
          <li key={i} className="flex gap-2.5 text-[14px] leading-snug"><span className="mt-[7px] size-1.5 shrink-0 rounded-full bg-ink-3" />{x}</li>
        ))}
      </ul>
    </Card>
  )
}

/* ---------- motivation letter ---------- */

export function LetterSection({ opportunityId, letters }: { opportunityId: string; letters: Doc[] }) {
  const qc = useQueryClient()
  const [open, setOpen] = useState(false)
  const letter = letters.find((d) => d.kind === 'letter' && d.source === 'ai') ?? letters.find((d) => d.kind === 'letter' && d.content)
  const linked = letters.filter((d) => d.kind === 'letter' && d.external_url && d !== letter)
  const write = useMutation({
    mutationFn: () => post<Doc>(`opportunities/${opportunityId}/letter`),
    onSuccess: () => { qc.invalidateQueries(); setOpen(true) },
  })

  return (
    <Section title="Motivatiebrief">
      {letter ? (
        <Card className="overflow-hidden" onClick={() => setOpen(true)}>
          <div className="flex items-center gap-3 px-4 pt-4">
            <span className="grid size-10 place-items-center rounded-[12px] bg-accent-soft text-accent"><PenLine size={18} /></span>
            <div className="min-w-0 flex-1">
              <p className="text-[15px] font-semibold">Versie {letter.version}</p>
              <p className="text-[12px] text-ink-3">{relative(letter.updated_at)}{letter.model ? ` · ${letter.model}` : ''}</p>
            </div>
            <LetterStatus status={letter.status} />
          </div>
          <p className="line-clamp-4 whitespace-pre-line px-4 pb-4 pt-3 text-[14px] leading-relaxed text-ink-2">{letter.content}</p>
          {letter.notes?.length > 0 && letter.status === 'draft' && (
            <p className="flex items-center gap-2 border-t border-line px-4 py-3 text-[13px] text-caution"><TriangleAlert size={14} />{letter.notes.length} punt{letter.notes.length === 1 ? '' : 'en'} om te controleren</p>
          )}
        </Card>
      ) : (
        <Card className="p-4">
          <div className="flex items-start gap-3">
            <span className="grid size-10 shrink-0 place-items-center rounded-full bg-accent-soft text-accent"><Sparkles size={18} /></span>
            <div className="min-w-0 flex-1">
              <p className="text-[15px] font-semibold">Eerste versie laten schrijven</p>
              <p className="mt-0.5 text-[13px] leading-snug text-ink-3">Op basis van je profiel, je bewijs en deze vacature. Daarna haalt een tweede ronde de AI-toon eruit. Jij reviewt en keurt goed.</p>
            </div>
          </div>
          <div className="mt-4">
            <Button full onClick={() => write.mutate()} disabled={write.isPending}>
              {write.isPending ? <><RefreshCw size={16} className="animate-spin" />Schrijven… (± 1 minuut)</> : <><PenLine size={16} />Schrijf motivatiebrief</>}
            </Button>
          </div>
          {write.error && <p className="mt-2 text-[13px] text-negative">{String(write.error.message)}</p>}
        </Card>
      )}
      {linked.map((d) => (
        <a key={d.id} href={d.external_url!} target="_blank" rel="noreferrer noopener" className="mt-2 flex items-center gap-3 rounded-card bg-surface px-4 py-3.5 shadow-card">
          <span className="grid size-9 place-items-center rounded-[10px] bg-subtle text-ink-2"><FileText size={16} /></span>
          <span className="min-w-0 flex-1 truncate text-[14px]">{d.title} <span className="text-ink-3">· Google Drive</span></span>
          <LetterStatus status={d.status} />
        </a>
      ))}
      {open && letter && <LetterSheet letter={letter} opportunityId={opportunityId} onClose={() => setOpen(false)} />}
    </Section>
  )
}

function LetterStatus({ status }: { status: string }) {
  return <Pill tone={status === 'approved' ? 'positive' : status === 'sent' ? 'neutral' : 'accent'}>{status === 'approved' ? 'Goedgekeurd' : status === 'sent' ? 'Verstuurd' : 'Concept'}</Pill>
}

function LetterSheet({ letter, opportunityId, onClose }: { letter: Doc; opportunityId: string; onClose: () => void }) {
  const qc = useQueryClient()
  const [text, setText] = useState(letter.content)
  const [copied, setCopied] = useState(false)
  useEffect(() => setText(letter.content), [letter.content])
  const dirty = text !== letter.content
  const done = () => qc.invalidateQueries()
  const save = useMutation({ mutationFn: () => fetch(`/api/documents/${letter.id}`, { method: 'PUT', headers: { 'Content-Type': 'application/json', 'X-COS': '1' }, body: JSON.stringify({ content: text }) }).then((r) => { if (!r.ok) throw new Error(String(r.status)) }), onSuccess: done })
  const humanize = useMutation({ mutationFn: async () => { if (dirty) await save.mutateAsync(); return post(`documents/${letter.id}/humanize`) }, onSuccess: done })
  const rewrite = useMutation({ mutationFn: () => post(`opportunities/${opportunityId}/letter`), onSuccess: done })
  const approve = useMutation({ mutationFn: async () => { if (dirty) await save.mutateAsync(); return post(`documents/${letter.id}/approve`) }, onSuccess: done })
  const busy = save.isPending || humanize.isPending || rewrite.isPending || approve.isPending
  const copy = async () => { try { await navigator.clipboard.writeText(text); setCopied(true); setTimeout(() => setCopied(false), 1800) } catch { /* clipboard blocked */ } }
  const words = text.trim() ? text.trim().split(/\s+/).length : 0
  const error = save.error || humanize.error || rewrite.error || approve.error

  return (
    <div className="fixed inset-0 z-50 flex flex-col bg-canvas md:items-center md:bg-black/50 md:p-8 md:backdrop-blur-sm" onClick={(e) => e.stopPropagation()}>
      <div className="flex min-h-0 w-full flex-1 flex-col bg-canvas md:max-w-3xl md:rounded-[28px] md:shadow-lift">
        <header className="flex items-center gap-3 border-b border-line px-5 pb-3 pt-[max(0.75rem,env(safe-area-inset-top))]">
          <button onClick={onClose} aria-label="Sluiten" className="grid size-10 place-items-center rounded-full bg-subtle text-ink-2"><X size={18} /></button>
          <div className="min-w-0 flex-1">
            <p className="text-[15px] font-semibold">Motivatiebrief</p>
            <p className="text-[12px] text-ink-3">Versie {letter.version} · {words} woorden{dirty ? ' · niet opgeslagen' : ''}</p>
          </div>
          <LetterStatus status={letter.status} />
        </header>

        {letter.notes?.length > 0 && (
          <div className="mx-5 mt-4 rounded-[16px] bg-caution-soft p-3.5 text-caution">
            <p className="flex items-center gap-2 text-[13px] font-semibold"><TriangleAlert size={14} />Controleer vóór verzenden</p>
            <ul className="mt-1.5 space-y-1 text-[13px]">{letter.notes.map((n, i) => <li key={i}>· {n}</li>)}</ul>
          </div>
        )}

        <textarea value={text} onChange={(e) => setText(e.target.value)} spellCheck lang="nl"
                  className="min-h-0 flex-1 resize-none bg-transparent px-5 py-4 text-[15px] leading-[1.7] outline-none" />

        {error && <p className="px-5 pb-2 text-[13px] text-negative">{String(error.message)}</p>}
        <footer className="border-t border-line px-4 pb-[calc(0.75rem+env(safe-area-inset-bottom))] pt-3">
          <div className="no-scrollbar flex gap-2 overflow-x-auto">
            <SheetButton onClick={copy} icon={copied ? <Check size={15} /> : <Copy size={15} />}>{copied ? 'Gekopieerd' : 'Kopiëren'}</SheetButton>
            {dirty && <SheetButton onClick={() => save.mutate()} disabled={busy} icon={<Check size={15} />}>Opslaan</SheetButton>}
            <SheetButton onClick={() => humanize.mutate()} disabled={busy} icon={<Wand2 size={15} className={clsx(humanize.isPending && 'animate-pulse')} />}>{humanize.isPending ? 'Bezig…' : 'Minder AI-toon'}</SheetButton>
            <SheetButton onClick={() => { if (!dirty || confirm('Je wijzigingen gaan verloren. Opnieuw schrijven?')) rewrite.mutate() }} disabled={busy}
                         icon={<RefreshCw size={15} className={clsx(rewrite.isPending && 'animate-spin')} />}>{rewrite.isPending ? 'Schrijven…' : 'Opnieuw'}</SheetButton>
          </div>
          <div className="mt-2.5">
            <Button full onClick={() => approve.mutate()} disabled={busy || (letter.status === 'approved' && !dirty)}>
              <Check size={16} />{letter.status === 'approved' && !dirty ? 'Goedgekeurd' : 'Goedkeuren'}
            </Button>
          </div>
        </footer>
      </div>
    </div>
  )
}

function SheetButton({ children, onClick, icon, disabled }: { children: ReactNode; onClick: () => void; icon: ReactNode; disabled?: boolean }) {
  return (
    <button onClick={onClick} disabled={disabled}
            className="flex h-10 shrink-0 items-center gap-1.5 rounded-full bg-subtle px-4 text-[13px] font-semibold text-ink disabled:opacity-40 active:scale-95">
      {icon}{children}
    </button>
  )
}

/* ---------- vacancy text, readable ---------- */

type Block = { kind: 'h' | 'p' | 'li'; text: string }

/** Turns a scraped vacancy into headings, paragraphs and bullet lists instead of one wall of text. */
// Section headings vacancy texts use, Dutch and English; inside a run of text they start a new section.
const HEADINGS = [
  'wat ga je doen', 'wat ga jij doen', 'wie ben jij', 'wie ben je', 'wat vragen wij', 'wat wij vragen', 'wat bieden wij', 'wat wij bieden',
  'wat krijg je', 'waar ga je werken', 'over ons', 'over de organisatie', 'het team', 'jouw profiel', 'functie-eisen', 'functieomschrijving',
  'arbeidsvoorwaarden', 'meer informatie', 'sollicitatieprocedure',
  'about us', 'about the role', 'the role', 'your role', "what you'll do", 'what you will do', 'responsibilities', 'key responsibilities',
  'requirements', 'qualifications', 'who you are', "what you'll bring", 'what you bring', 'nice to have', 'what we offer', 'benefits', 'perks',
]
const escape = (x: string) => x.replace(/[-/\\^$*+?.()|[\]{}]/g, '\\$&')
const HEADING_INLINE = new RegExp(`\\s(?=(?:${HEADINGS.map(escape).join('|')})\\s*[?:])`, 'gi')

/** Plain or markdown-ish vacancy text into headings, bullets and readable paragraphs. */
export function blocks(raw: string): Block[] {
  // NFKC turns LinkedIn's "bold" Unicode letters (𝗕𝗨𝗦𝗜𝗡𝗘𝗦𝗦) back into plain text; invisible spacer characters go.
  const text = raw.normalize('NFKC').replace(/[⠀​‌‍⁠﻿ ]/g, ' ').replace(/\r/g, '')
    .replace(/\*\*(.+?)\*\*/g, '$1').replace(/\s[•·▪◦]\s/g, '\n• ').replace(HEADING_INLINE, '\n')
  const out: Block[] = []
  for (const original of text.split('\n')) {
    const line = original.trim()
    if (!/[\p{L}\p{N}]/u.test(line)) continue
    const bullet = line.match(/^([-*•·▪◦➤►▶✓✔✅👉]|\p{Extended_Pictographic}️?|\d+[.)])\s*(.*\p{L}.*)$/u)
    if (bullet) { out.push({ kind: 'li', text: bullet[2] }); continue }
    const heading = line.match(/^#{1,6}\s+(.*)$/)
    const known = HEADINGS.find((h) => line.toLowerCase().startsWith(h))
    if (known && line.length > known.length + 2 && /^[^?:]{0,40}[?:]/.test(line)) {
      // "Wat ga je doen? Je beheert ..." becomes a heading plus the rest as text
      const cut = line.search(/[?:]/) + 1
      out.push({ kind: 'h', text: line.slice(0, cut).replace(/:$/, '') })
      pushParagraphs(out, line.slice(cut).trim())
      continue
    }
    const shortTitle = line.length <= 40 && !/[.!?,;]$/.test(line) && line.split(' ').length <= 6
    const caps = line.length <= 60 && line === line.toUpperCase() && /[A-Z]/.test(line)
    if (heading || (line.length <= 60 && /:$/.test(line)) || shortTitle || caps) {
      out.push({ kind: 'h', text: (heading ? heading[1] : line).replace(/:$/, '') })
      continue
    }
    pushParagraphs(out, line)
  }
  return out
}

/** Long runs of text become paragraphs of about three sentences. */
function pushParagraphs(out: Block[], text: string) {
  if (!text) return
  if (text.length < 450) { out.push({ kind: 'p', text }); return }
  const sentences = text.match(/[^.!?]+[.!?]+(?:\s|$)|[^.!?]+$/g) ?? [text]
  for (let i = 0; i < sentences.length; i += 3) out.push({ kind: 'p', text: sentences.slice(i, i + 3).join('').trim() })
}

export function VacancyText({ text }: { text: string }) {
  const [open, setOpen] = useState(true)
  const parts = blocks(text)
  return (
    <Section title="Vacature" action={
      <button onClick={() => setOpen(!open)} className="flex items-center gap-1 text-[13px] text-ink-3 transition hover:text-ink">
        {text.split(/\s+/).length} woorden<ChevronDown size={15} className={clsx('transition-transform', open && 'rotate-180')} />
      </button>}>
      <Card className="px-5 py-5 md:px-7 md:py-6">
        {open ? (
          <div className="max-w-[68ch] space-y-3 text-[15px] leading-[1.7] text-ink-2">
            {parts.map((b, i) =>
              b.kind === 'h' ? <h3 key={i} className="pt-3 text-[16px] font-semibold tracking-tight text-ink first:pt-0">{b.text}</h3> :
              b.kind === 'li' ? <p key={i} className="flex gap-3 pl-1"><span className="mt-[11px] size-1.5 shrink-0 rounded-full bg-accent/70" />{b.text}</p> :
              <p key={i}>{b.text}</p>)}
          </div>
        ) : (
          <button onClick={() => setOpen(true)} className="text-[14px] text-ink-3 hover:text-ink">Tekst tonen</button>
        )}
      </Card>
    </Section>
  )
}
