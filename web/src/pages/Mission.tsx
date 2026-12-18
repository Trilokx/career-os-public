import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { AlertTriangle, Check, Copy, FileText, Package, Printer, ShieldCheck } from 'lucide-react'
import { MISSION_PARTS, post, relative, type Doc, type PackageResult, type ScreeningAnswer, type SheetField, type Signals } from '../api'
import { Button, Card, Pill, RouteChip, Section } from '../ui'

/** Why the radar put this job in front of you: the score's parts, the reasons and what to check. */
export function MissionCard({ signals, parts }: { signals?: Signals; parts?: Record<string, number> | null }) {
  if (signals?.mission_score == null) return null
  return (
    <Section title="Waarom deze kans">
      <Card className="p-4">
        <div className="flex items-center gap-3">
          <span className="text-[34px] font-semibold leading-none tabular-nums tracking-tight">{Math.round(signals.mission_score)}</span>
          <span className="text-[13px] leading-tight text-ink-3">missie-score<br />van 100</span>
          <span className="ml-auto"><RouteChip signals={signals} /></span>
        </div>
        {parts && (
          <div className="mt-4 space-y-2">
            {MISSION_PARTS.map((p) => (
              <div key={p.key} className="grid grid-cols-[120px_1fr_44px] items-center gap-3 text-[12px]">
                <span className="text-ink-2">{p.label}</span>
                <span className="h-1.5 overflow-hidden rounded-full bg-subtle">
                  <span className="block h-full rounded-full bg-accent" style={{ width: `${Math.min(100, ((parts[p.key] ?? 0) / p.max) * 100)}%` }} />
                </span>
                <span className="text-right tabular-nums text-ink-3">{parts[p.key] ?? 0}/{p.max}</span>
              </div>
            ))}
          </div>
        )}
        {(signals.mission_reasons ?? []).length > 0 && (
          <ul className="mt-4 space-y-1.5">
            {signals.mission_reasons!.map((r, i) => (
              <li key={i} className="flex gap-2 text-[14px]"><Check size={16} className="mt-0.5 shrink-0 text-positive" />{r}</li>
            ))}
          </ul>
        )}
        {(signals.mission_gaps ?? []).length > 0 && (
          <div className="mt-3 rounded-[14px] bg-caution-soft p-3">
            <p className="text-[12px] font-medium text-caution">Let op</p>
            <ul className="mt-1 space-y-1 text-[14px]">{signals.mission_gaps!.map((g, i) => <li key={i}>{g}</li>)}</ul>
          </div>
        )}
      </Card>
    </Section>
  )
}

function CopyButton({ text, label = 'Kopieer' }: { text: string; label?: string }) {
  const [done, setDone] = useState(false)
  return (
    <button onClick={() => { void navigator.clipboard.writeText(text); setDone(true); setTimeout(() => setDone(false), 1500) }}
            className="inline-flex shrink-0 items-center gap-1 rounded-full bg-subtle px-2.5 py-1 text-[12px] font-medium text-ink-2 active:scale-95">
      {done ? <Check size={13} /> : <Copy size={13} />}{done ? 'Gekopieerd' : label}
    </button>
  )
}

function parseAnswers(doc?: Doc): { sheet: SheetField[]; answers: ScreeningAnswer[] } {
  try {
    const body = JSON.parse(doc?.content || '{}')
    return { sheet: body.sheet ?? [], answers: body.answers ?? [] }
  } catch { return { sheet: [], answers: [] } }
}

/** One click: tailored CV, letter and screening answers. Nothing is ever sent; you read, download and submit yourself. */
export function PackageSection({ opportunityId, documents }: { opportunityId: string; documents: Doc[] }) {
  const qc = useQueryClient()
  const [questions, setQuestions] = useState('')
  const make = useMutation({
    mutationFn: () => post<PackageResult>(`opportunities/${opportunityId}/package`,
      { questions: questions.split('\n').map((q) => q.trim()).filter(Boolean) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['opportunity', opportunityId] }),
  })
  const cv = documents.find((d) => d.kind === 'cv')
  const answersDoc = documents.find((d) => d.kind === 'answers')
  const { sheet, answers } = parseAnswers(answersDoc)
  const gaps = make.data?.gaps ?? []

  return (
    <Section title="Sollicitatiepakket">
      <Card className="p-4">
        {!cv && (
          <p className="flex gap-2 text-[14px] text-ink-2">
            <Package size={18} className="mt-0.5 shrink-0 text-accent" />
            Cv op maat, motivatiebrief en antwoorden op screeningvragen, alleen op basis van je echte cv. Er wordt nooit iets verstuurd.
          </p>
        )}
        {cv && (
          <div className="flex items-center gap-3">
            <span className="grid size-10 shrink-0 place-items-center rounded-[12px] bg-accent-soft text-accent"><FileText size={18} /></span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-[14px] font-medium">{cv.title}</p>
              <p className="text-[12px] text-ink-3">Versie {cv.version} · {cv.status === 'sent' ? 'verstuurd' : 'concept'} · {relative(cv.updated_at)}</p>
            </div>
            <Button tone="secondary" size="sm" href={`/api/documents/${cv.id}/view`}><Printer size={15} />Bekijk en print</Button>
          </div>
        )}
        {cv && cv.notes.length > 0 && (
          <div className="mt-3 rounded-[14px] bg-subtle p-3">
            <p className="flex items-center gap-1.5 text-[12px] font-medium text-ink-3"><ShieldCheck size={13} />Eerst checken · wordt niet geclaimd</p>
            <ul className="mt-1 space-y-1 text-[13px] text-ink-2">{cv.notes.slice(0, 8).map((n, i) => <li key={i}>{n}</li>)}</ul>
          </div>
        )}
        {gaps.length > 0 && (
          <p className="mt-2 text-[12px] text-ink-3">Gemaakt voor ${make.data!.cost_usd.toFixed(3)} · {make.data!.keywords_covered.length} termen uit de vacature eerlijk gedekt</p>
        )}

        <label className="mt-4 block text-[12px] font-medium text-ink-3" htmlFor="screening">Screeningvragen uit het formulier (één per regel, optioneel)</label>
        <textarea id="screening" value={questions} onChange={(e) => setQuestions(e.target.value)} rows={3}
                  placeholder={'Why do you want to work here?\nHow many years of implementation experience do you have?'}
                  className="mt-1.5 w-full resize-y rounded-[14px] bg-subtle px-3.5 py-2.5 text-[14px] outline-none placeholder:text-ink-3 focus:ring-2 focus:ring-accent/40" />
        <div className="mt-3 flex items-center gap-2">
          <Button onClick={() => make.mutate()} disabled={make.isPending}>
            <Package size={16} />{make.isPending ? 'Bezig, ±30 s' : cv ? 'Pakket opnieuw maken' : 'Maak sollicitatiepakket'}
          </Button>
          {make.error && <span className="text-[13px] text-negative">{String(make.error.message)}</span>}
        </div>

        {answers.length > 0 && (
          <div className="mt-5 space-y-3">
            <p className="text-[12px] font-medium uppercase tracking-wide text-ink-3">Antwoorden</p>
            {answers.map((a, i) => (
              <div key={i} className={clsx('rounded-[14px] p-3', a.needs_confirmation ? 'bg-caution-soft' : 'bg-subtle')}>
                <div className="flex items-start gap-2">
                  <p className="min-w-0 flex-1 text-[13px] font-medium">{a.question}</p>
                  <CopyButton text={a.answer} />
                </div>
                <p className="mt-1.5 whitespace-pre-line text-[14px] leading-relaxed">{a.answer}</p>
                <p className="mt-1.5 flex items-center gap-1 text-[12px] text-ink-3">
                  {a.needs_confirmation && <AlertTriangle size={12} className="text-caution" />}{a.basis}
                </p>
              </div>
            ))}
          </div>
        )}

        {sheet.length > 0 && (
          <div className="mt-5">
            <p className="text-[12px] font-medium uppercase tracking-wide text-ink-3">Invulhulp formulier</p>
            <ul className="mt-2 divide-y divide-line rounded-[14px] bg-subtle">
              {sheet.map((f, i) => (
                <li key={i} className="flex items-center gap-3 px-3.5 py-2.5">
                  <span className="w-36 shrink-0 text-[12px] text-ink-3">{f.field}</span>
                  <span className={clsx('min-w-0 flex-1 truncate text-[14px]', f.value.includes('[invullen') && 'text-caution')}>{f.value}</span>
                  {!f.value.startsWith('[invullen') && <CopyButton text={f.value} label="" />}
                </li>
              ))}
            </ul>
          </div>
        )}
        <p className="mt-4 flex items-center gap-1.5 text-[12px] text-ink-3"><ShieldCheck size={13} />Career OS verstuurt nooit iets. Elke versie blijft bewaard.</p>
        {answersDoc && <Pill tone="neutral">Antwoorden v{answersDoc.version}</Pill>}
      </Card>
    </Section>
  )
}
