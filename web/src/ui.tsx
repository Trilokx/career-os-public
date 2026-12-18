import { useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { ChevronRight, GraduationCap, Moon, Sun } from 'lucide-react'
import { setTheme, useTheme } from './theme'
import { post, companyName, logoUrl, matchPercent, placeLabel, ROUTE_LABEL, ROUTE_TONE, TRACK_COLOR, TRACK_LABEL, STAGE_LABEL, type Item, type Signals, type Triage } from './api'
import { go } from './router'

/* ---------- brand ---------- */

/** The Career OS mark: a "C." built exactly like FinOS's "F.": a tile in the ink colour, the letter in the surface colour
 * (so it inverts with light and dark mode), and a coloured dot. */
export function BrandMark({ size = 32 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden className="block flex-none">
      <rect width="32" height="32" rx="9" fill="var(--color-ink)" />
      <path d="M19.4 11.5 A7 7 0 1 0 19.4 20.5" fill="none" stroke="var(--color-surface)" strokeWidth="4" strokeLinecap="round" />
      <circle cx="23.4" cy="23.2" r="2.6" fill="#7c6cff" />
    </svg>
  )
}

export function Wordmark({ size = 32 }: { size?: number }) {
  return (
    <span className="inline-flex items-center gap-[11px]">
      <BrandMark size={size} />
      <span className="text-[16.5px] font-[650] tracking-[-0.02em]">Career OS</span>
    </span>
  )
}

/** One tap flips between light and dark; Dossier > Systeem can hand it back to the system. */
export function ThemeButton({ className }: { className?: string }) {
  const [, shown] = useTheme()
  return (
    <button onClick={() => setTheme(shown === 'dark' ? 'light' : 'dark')} aria-label={shown === 'dark' ? 'Lichte modus' : 'Donkere modus'}
            className={clsx('grid size-9 place-items-center rounded-full text-ink-2 shadow-card transition-transform active:scale-90 glass', className)}>
      {shown === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
    </button>
  )
}

/* ---------- layout ---------- */

export function Page({ title, eyebrow, action, children, wide }: { title?: string; eyebrow?: ReactNode; action?: ReactNode; children: ReactNode; wide?: boolean }) {
  return (
    <div className={clsx('rise mx-auto w-full px-5 pb-32 pt-[max(1.5rem,env(safe-area-inset-top))] md:px-8 md:pb-16 md:pt-12', wide ? 'max-w-[1720px]' : 'max-w-2xl lg:max-w-6xl')}>
      {(title || eyebrow) && (
        <header className="mb-7 flex items-end justify-between gap-4">
          <div className="min-w-0">
            {eyebrow && <p className="text-[13px] font-medium text-ink-3">{eyebrow}</p>}
            {title && <h1 className="mt-0.5 text-display font-semibold">{title}</h1>}
          </div>
          {action}
        </header>
      )}
      {children}
    </div>
  )
}

export function Section({ title, action, children, className }: { title?: string; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={clsx('mt-9 first:mt-0', className)}>
      {(title || action) && (
        <div className="mb-3 flex items-baseline justify-between">
          {title && <h2 className="text-[17px] font-semibold tracking-tight">{title}</h2>}
          {action}
        </div>
      )}
      {children}
    </section>
  )
}

export function Card({ children, className, onClick }: { children: ReactNode; className?: string; onClick?: () => void }) {
  return (
    <div onClick={onClick}
         className={clsx('rounded-card bg-surface shadow-card', onClick && 'cursor-pointer transition-all duration-200 hover:-translate-y-0.5 hover:shadow-lift active:scale-[0.99]', className)}>
      {children}
    </div>
  )
}

export function LinkAction({ children, onClick }: { children: ReactNode; onClick: () => void }) {
  return <button onClick={onClick} className="group flex items-center gap-0.5 text-[15px] font-medium text-accent">{children}<ChevronRight size={16} className="transition-transform group-hover:translate-x-0.5" /></button>
}

/* ---------- identity ---------- */

const PALETTE = ['#4338ca', '#0f766e', '#b45309', '#be123c', '#7c3aed', '#0369a1', '#4d7c0f', '#c2410c', '#1d4ed8', '#86198f']
const NOISE = /^(gemeente|ministerie( van)?|de|het|the|stichting|b\.?v\.?|n\.?v\.?|en|van|voor|algemene)$/i

export function initials(name: string): string {
  const words = companyName(name).split(/[\s\-/]+/).filter((w) => w && !NOISE.test(w))
  const pick = words.length ? words : companyName(name).split(/\s+/)
  return ((pick[0]?.[0] ?? '') + (pick[1]?.[0] ?? '')).toUpperCase() || '·'
}

export function Monogram({ name, size = 44, logo }: { name: string; size?: number; logo?: string | null }) {
  const [broken, setBroken] = useState(false)
  if (logo && !broken) {
    // Logos sit on a white tile like app icons, so dark marks stay visible in dark mode.
    return (
      <span className="grid shrink-0 place-items-center overflow-hidden rounded-[30%] bg-white ring-1 ring-black/5" style={{ width: size, height: size }}>
        <img src={logo} alt="" loading="lazy" onError={() => setBroken(true)}
             className="object-contain" style={{ width: size * 0.66, height: size * 0.66 }} />
      </span>
    )
  }
  let h = 0
  for (const c of name) h = (h * 31 + c.charCodeAt(0)) >>> 0
  return (
    <span className="grid shrink-0 place-items-center rounded-[30%] font-semibold text-white"
          style={{ width: size, height: size, background: PALETTE[h % PALETTE.length], fontSize: size * 0.36, letterSpacing: '-0.02em' }}>
      {initials(name)}
    </span>
  )
}

export function MatchRing({ item, size = 44 }: { item: Pick<Item, 'fit_score' | 'radar_score'>; size?: number }) {
  const pct = matchPercent(item)
  if (pct == null) return null
  const r = size / 2 - 3
  const c = 2 * Math.PI * r
  const tone = pct >= 75 ? 'var(--color-positive)' : pct >= 55 ? 'var(--color-accent)' : 'var(--color-ink-3)'
  return (
    <span className="relative grid shrink-0 place-items-center" style={{ width: size, height: size }} title={item.fit_score ? 'AI-fit' : 'Radar-match'}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--color-subtle)" strokeWidth="3.5" />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={tone} strokeWidth="3.5" strokeLinecap="round"
                strokeDasharray={c} strokeDashoffset={c * (1 - pct / 100)} />
      </svg>
      <span className="absolute text-[12px] font-semibold tabular-nums">{pct}</span>
    </span>
  )
}

/* ---------- facts ---------- */

export function Pill({ children, tone = 'neutral', icon }: { children: ReactNode; tone?: 'neutral' | 'accent' | 'positive' | 'caution' | 'negative' | 'inverse'; icon?: ReactNode }) {
  const tones = {
    neutral: 'bg-subtle text-ink-2', accent: 'bg-accent-soft text-accent', positive: 'bg-positive-soft text-positive',
    caution: 'bg-caution-soft text-caution', negative: 'bg-negative-soft text-negative', inverse: 'bg-white/15 text-white',
  }
  return <span className={clsx('inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-1 text-[12px] font-medium', tones[tone])}>{icon}{children}</span>
}

export function Tile({ icon, label, value, tone }: { icon: ReactNode; label: string; value: ReactNode; tone?: 'caution' | 'positive' }) {
  return (
    <div className="rounded-[16px] bg-surface px-3.5 py-3 shadow-card">
      <span className={clsx('text-ink-3', tone === 'caution' && 'text-caution', tone === 'positive' && 'text-positive')}>{icon}</span>
      <p className="mt-2 text-[15px] font-semibold leading-tight">{value}</p>
      <p className="mt-0.5 text-[12px] text-ink-3">{label}</p>
    </div>
  )
}

/** The route to the target region the radar found, plus a training badge: the two facts the mission ranks on first. */
export function RouteChip({ signals, compact }: { signals?: Signals; compact?: boolean }) {
  const route = signals?.mission_route
  if (!route) return null
  return (
    <span className="inline-flex items-center gap-1">
      <Pill tone={ROUTE_TONE[route]}>{ROUTE_LABEL[route]}</Pill>
      {signals?.training && (compact ? <span title="Opleiding inbegrepen" className="text-positive"><GraduationCap size={15} /></span>
                                     : <Pill tone="positive" icon={<GraduationCap size={13} />}>Opleiding</Pill>)}
    </span>
  )
}

export function StagePill({ stage }: { stage: Item['stage'] }) {
  if (!stage) return null
  const tone = stage === 'ready' || stage === 'offer' || stage === 'accepted' ? 'positive' : stage === 'rejected' || stage === 'withdrawn' ? 'neutral' : 'accent'
  return <Pill tone={tone}>{STAGE_LABEL[stage]}</Pill>
}

/* ---------- rows ---------- */

export function Row({ item, meta, onClick }: { item: Item; meta?: ReactNode; onClick?: () => void }) {
  return (
    <button onClick={onClick ?? (() => go(`/kans/${item.id}`))}
            className="group hoverable-row flex w-full items-center gap-4 px-4 py-3.5 text-left">
      <Monogram name={item.company} size={40} logo={logoUrl(item)} />
      <span className="min-w-0 flex-1">
        <span className="block truncate text-[15px] font-medium">{item.title}</span>
        <span className="block truncate text-[13px] text-ink-3">{companyName(item.company)}{placeLabel(item.location) && ` · ${placeLabel(item.location)}`}</span>
        {item.signals?.mission_route && <span className="mt-1 hidden sm:block"><RouteChip signals={item.signals} compact /></span>}
      </span>
      {meta}
    </button>
  )
}

export function RowList({ children }: { children: ReactNode }) {
  return <Card className="divide-y divide-line overflow-hidden">{children}</Card>
}

/* ---------- controls ---------- */

export function Segmented<T extends string | number>({ value, options, onChange }: {
  value: T; options: { value: T; label: string }[]; onChange: (v: T) => void
}) {
  const index = Math.max(0, options.findIndex((o) => o.value === value))
  return (
    <div className="relative flex rounded-full bg-subtle p-1">
      {/* The thumb slides to the chosen option instead of jumping. */}
      <span className="absolute inset-y-1 left-1 rounded-full bg-surface shadow-card transition-transform duration-300 ease-[cubic-bezier(.2,.8,.2,1)]"
            style={{ width: `calc((100% - 8px) / ${options.length})`, transform: `translateX(${index * 100}%)` }} />
      {options.map((o) => (
        <button key={String(o.value)} type="button" onClick={() => onChange(o.value)}
                className={clsx('relative z-10 h-9 flex-1 rounded-full px-2 text-[13px] font-medium transition-colors duration-200',
                  o.value === value ? 'text-ink' : 'text-ink-3 hover:text-ink-2')}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

/** Tabs of different widths with one pill that glides to the active tab. */
export function PillTabs<T extends string>({ value, options, onChange, className }: {
  value: T; options: { value: T; label: ReactNode; title?: string }[]; onChange: (v: T) => void; className?: string
}) {
  const refs = useRef<Record<string, HTMLButtonElement | null>>({})
  const [box, setBox] = useState<{ left: number; width: number } | null>(null)
  useLayoutEffect(() => {
    const measure = () => { const el = refs.current[value]; if (el) setBox({ left: el.offsetLeft, width: el.offsetWidth }) }
    measure()
    window.addEventListener('resize', measure)
    return () => window.removeEventListener('resize', measure)
  }, [value, options.length])
  return (
    <div className={clsx('relative flex gap-1 rounded-full bg-subtle p-1', className)}>
      {box && <span className="absolute inset-y-1 rounded-full bg-ink shadow-card transition-all duration-300 ease-[cubic-bezier(.2,.8,.2,1)]"
                    style={{ left: box.left, width: box.width }} />}
      {options.map((o) => (
        <button key={o.value} ref={(el) => { refs.current[o.value] = el }} onClick={() => onChange(o.value)} aria-label={o.title} title={o.title}
                className={clsx('relative z-10 flex shrink-0 items-center justify-center rounded-full px-4 py-2 text-[14px] font-medium transition-colors duration-200',
                  o.value === value ? 'text-canvas' : 'text-ink-2 hover:text-ink')}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

/* ---------- actions ---------- */

export function useTriage() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, triage, reason }: { id: string; triage: Triage; reason?: string }) =>
      post(`opportunities/${id}/triage`, { triage, reason }),
    onSuccess: () => qc.invalidateQueries(),
  })
}

export type ButtonTone = 'primary' | 'secondary' | 'quiet' | 'inverse' | 'accent' | 'outline'

/** One pill shape for every action; tone says how strong the action is, an icon says what it does. */
export function Button({ children, onClick, tone = 'primary', disabled, href, type = 'button', full, size = 'md' }: {
  children: ReactNode; onClick?: () => void; tone?: ButtonTone; disabled?: boolean
  href?: string; type?: 'button' | 'submit'; full?: boolean; size?: 'sm' | 'md'
}) {
  const cls = clsx('inline-flex items-center justify-center gap-1.5 rounded-full font-semibold transition-all duration-200 ease-out',
    'enabled:hover:-translate-y-px enabled:active:translate-y-0 enabled:active:scale-[0.97] disabled:opacity-40 [&:is(a)]:hover:-translate-y-px',
    size === 'sm' ? 'h-9 px-3.5 text-[13px]' : 'h-12 px-5 text-[15px]',
    full && 'w-full',
    tone === 'primary' && 'bg-ink text-canvas hover:shadow-lift hover:bg-ink/90',
    tone === 'secondary' && 'bg-subtle text-ink hover:bg-line',
    tone === 'accent' && 'bg-accent-soft text-accent hover:bg-accent hover:text-white hover:shadow-lift',
    tone === 'outline' && 'border border-line bg-surface/40 text-ink-2 hover:border-ink-3 hover:bg-surface hover:text-ink hover:shadow-card',
    tone === 'quiet' && 'text-ink-2 hover:bg-subtle hover:text-ink',
    tone === 'inverse' && 'bg-white text-[#171717] hover:shadow-lift')
  if (href) return <a className={cls} href={href} target="_blank" rel="noreferrer noopener">{children}</a>
  return <button type={type} className={cls} onClick={onClick} disabled={disabled}>{children}</button>
}

/** A direction named, not just coloured: a dot alone means nothing to a reader. */
export function TrackTag({ track }: { track: string | null | undefined }) {
  if (!track || track === 'unknown' || !TRACK_LABEL[track]) return null
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-subtle px-2 py-0.5 text-[11px] font-medium text-ink-2">
      <span className="size-1.5 rounded-full" style={{ background: TRACK_COLOR[track] }} />{TRACK_LABEL[track]}
    </span>
  )
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-card border border-dashed border-line px-6 py-10 text-center">
      <p className="font-medium">{title}</p>
      {children && <p className="mt-1 text-sm text-ink-3">{children}</p>}
    </div>
  )
}

export function Skeleton({ rows = 3, tall }: { rows?: number; tall?: boolean }) {
  return (
    <div className="space-y-3">
      {Array.from({ length: rows }).map((_, i) => <div key={i} className={clsx('animate-pulse rounded-card bg-subtle', tall ? 'h-48' : 'h-20')} />)}
    </div>
  )
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <Card className="p-4">
      <p className="text-[28px] font-semibold leading-none tabular-nums tracking-tight">{value}</p>
      <p className="mt-2 text-[13px] text-ink-2">{label}</p>
      {hint && <p className="text-[12px] text-ink-3">{hint}</p>}
    </Card>
  )
}
