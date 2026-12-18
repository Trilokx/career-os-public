import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Mail, RotateCcw, X } from 'lucide-react'
import { companyName, get, logoUrl, post, relative, STAGE_LABEL, type MailItem, type MailStatus, type Stage } from '../api'
import { Button, Card, Monogram, Pill, Section } from '../ui'
import { go } from '../router'

const ASK: Partial<Record<Stage, string>> = { rejected: 'Afgewezen', in_process: 'Uitgenodigd', offer: 'Aanbod', submitted: 'Verstuurd' }

/** Mail that changed something by itself (undo-able) and mail that needs one tap. Hidden when there is nothing. */
export function MailSection() {
  const qc = useQueryClient()
  const mail = useQuery({ queryKey: ['mail'], queryFn: () => get<{ review: MailItem[]; applied: MailItem[] }>('mail/review') })
  const done = () => qc.invalidateQueries()
  const apply = useMutation({ mutationFn: ({ id, stage }: { id: string; stage: Stage }) => post(`messages/${id}/apply`, { stage }), onSuccess: done })
  const ignore = useMutation({ mutationFn: (id: string) => post(`messages/${id}/ignore`), onSuccess: done })
  const undo = useMutation({ mutationFn: (id: string) => post(`messages/${id}/undo`), onSuccess: done })
  const d = mail.data
  if (!d || (!d.review.length && !d.applied.length)) return null

  return (
    <Section title="Uit je mail" action={<span className="flex items-center gap-1.5 text-[12px] text-ink-3"><Mail size={13} />Gmail</span>}>
      <Card className="divide-y divide-line overflow-hidden">
        {d.review.map((m) => (
          <div key={m.id} className="hoverable-row px-4 py-3.5">
            <div className="flex items-start gap-3">
              {m.company ? <Monogram name={m.company} size={36} logo={logoUrl(m)} /> : <span className="grid size-9 place-items-center rounded-full bg-subtle text-ink-2"><Mail size={16} /></span>}
              <button onClick={() => m.opportunity_id && go(`/kans/${m.opportunity_id}`)} className="min-w-0 flex-1 text-left">
                <p className="text-[14px] font-semibold leading-snug">
                  {m.suggested_stage && m.company ? `${ASK[m.suggested_stage] ?? STAGE_LABEL[m.suggested_stage]} bij ${companyName(m.company)}?` : m.subject}
                </p>
                <p className="mt-0.5 line-clamp-2 text-[13px] text-ink-3">{m.summary || m.subject} · {relative(m.received_at)}</p>
              </button>
            </div>
            <div className="mt-2.5 flex gap-2 pl-12">
              {m.suggested_stage && m.title && (
                <Button size="sm" tone="primary" onClick={() => apply.mutate({ id: m.id, stage: m.suggested_stage! })} disabled={apply.isPending}><Check size={14} />Klopt</Button>
              )}
              <Button size="sm" tone="outline" onClick={() => ignore.mutate(m.id)} disabled={ignore.isPending}><X size={14} />Negeren</Button>
            </div>
          </div>
        ))}
        {d.applied.map((m) => (
          <div key={m.id} className="hoverable-row flex items-center gap-3 px-4 py-3.5">
            <Monogram name={m.company ?? '?'} size={36} logo={logoUrl(m)} />
            <button onClick={() => m.opportunity_id && go(`/kans/${m.opportunity_id}`)} className="min-w-0 flex-1 text-left">
              <p className="truncate text-[14px] font-medium">{m.company ? companyName(m.company) : m.subject}</p>
              <p className="truncate text-[12px] text-ink-3">Automatisch: {m.stage ? STAGE_LABEL[m.stage] : ''} · {relative(m.received_at)}</p>
            </button>
            {m.from_stage && (
              <button onClick={() => undo.mutate(m.id)} disabled={undo.isPending}
                      className="flex h-8 shrink-0 items-center gap-1 rounded-full px-3 text-[12px] font-semibold text-ink-2 transition hover:bg-subtle hover:text-ink">
                <RotateCcw size={13} />Ongedaan
              </button>
            )}
          </div>
        ))}
      </Card>
    </Section>
  )
}

/** Dossier > Systeem: is Gmail connected, what did it do, and how to connect it. */
export function GmailCard() {
  const status = useQuery({ queryKey: ['mail-status'], queryFn: () => get<MailStatus>('mail/status') })
  const s = status.data
  if (!s) return null
  const counts = s.counts ?? {}
  return (
    <Section title="Gmail">
      <Card className="p-4">
        <div className="flex items-center gap-3">
          <span className={`grid size-10 place-items-center rounded-full ${s.connected ? 'bg-positive-soft text-positive' : 'bg-subtle text-ink-3'}`}><Mail size={18} /></span>
          <div className="min-w-0 flex-1">
            <p className="text-[15px] font-semibold">{s.connected ? 'Gekoppeld · alleen lezen' : 'Nog niet gekoppeld'}</p>
            <p className="text-[12px] text-ink-3">
              {s.connected ? (s.last_scan ? `Laatst gelezen ${relative(s.last_scan.started_at)} · inbox, spam en reclame` : 'Eerste scan volgt binnen 15 minuten')
                : 'Afwijzingen, uitnodigingen en ontvangstbevestigingen werken je sollicitaties dan vanzelf bij.'}
            </p>
          </div>
        </div>
        {s.connected ? (
          <div className="mt-3 flex flex-wrap gap-1.5">
            <Pill tone="positive">{counts.applied ?? 0} automatisch verwerkt</Pill>
            <Pill tone="accent">{counts.review ?? 0} te bevestigen</Pill>
            <Pill>{(counts.skipped ?? 0) + (counts.ignored ?? 0)} niet relevant</Pill>
          </div>
        ) : (
          <ol className="mt-4 space-y-2 text-[13px] leading-snug text-ink-2">
            <li><span className="font-semibold text-ink">1.</span> Google Cloud: maak een project, zet de Gmail API aan, en het toestemmingsscherm op "External" → <b>In production</b>.</li>
            <li><span className="font-semibold text-ink">2.</span> Maak een OAuth-client van het type <b>Desktop app</b> en download de JSON.</li>
            <li><span className="font-semibold text-ink">3.</span> Zet die op de Mac als <code className="rounded bg-subtle px-1">~/.config/careeros/google-client.json</code>{s.client_file ? ' ✓ gevonden' : ''}.</li>
            <li><span className="font-semibold text-ink">4.</span> Draai op de Mac <code className="rounded bg-subtle px-1">careeros google-auth</code> en open de link.</li>
          </ol>
        )}
      </Card>
    </Section>
  )
}
