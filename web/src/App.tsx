import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { Compass, IdCard, Sparkles, SquareKanban, Sunrise } from 'lucide-react'
import { get, relative, type Health, type System } from './api'
import { go, useRoute } from './router'
import { ThemeButton, Wordmark } from './ui'
import Today from './pages/Today'
import Kansen from './pages/Kansen'
import Detail from './pages/Detail'
import Insights from './pages/Insights'
import Profile from './pages/Profile'

const NAV = [
  { path: '/', label: 'Vandaag', icon: Sunrise },
  { path: '/kansen', label: 'Kansen', icon: SquareKanban },
  { path: '/koers', label: 'Koers', icon: Compass },
  { path: '/dossier/profiel', label: 'Dossier', icon: IdCard },
]

function active(route: string, path: string) {
  if (path === '/') return route === '/'
  const root = path.split('/')[1]
  return route.split('/')[1] === root || (root === 'kansen' && (route.startsWith('/kans/') || route.startsWith('/pijplijn')))
}

export default function App() {
  const route = useRoute()
  const [, section, param] = route.split('/')
  const current = Math.max(0, NAV.findIndex((n) => active(route, n.path)))
  const page =
    section === 'kansen' || section === 'pijplijn' ? <Kansen /> :
    section === 'kans' && param ? <Detail id={param} key={param} /> :
    section === 'koers' ? <Insights /> :
    section === 'dossier' ? <Profile tab={param || 'profiel'} /> :
    <Today />

  return (
    <div className="min-h-dvh md:flex">
      <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 flex-col border-r border-line/70 px-4 py-6 md:flex">
        <div className="flex items-center justify-between px-2">
          <button onClick={() => go('/')}><Wordmark /></button>
          <ThemeButton />
        </div>
        <nav className="mt-10 space-y-1">
          {NAV.map(({ path, label, icon: Icon }) => {
            const on = active(route, path)
            return (
              <button key={path} onClick={() => go(path)}
                      className={clsx('group relative flex w-full items-center gap-3 rounded-[12px] px-3 py-2.5 text-[14px] transition-colors',
                        on ? 'bg-surface font-medium text-ink shadow-card' : 'text-ink-2 hover:bg-surface/60 hover:text-ink')}>
                {on && <span className="absolute -left-4 top-1/2 h-5 w-1 -translate-y-1/2 rounded-r-full bg-accent" />}
                <Icon size={18} strokeWidth={on ? 2 : 1.75} className={on ? 'text-accent' : ''} />{label}
              </button>
            )
          })}
        </nav>
        <SystemCard />
      </aside>

      <main className="min-w-0 flex-1">{page}</main>

      {/* Floating dock: the active pill slides between tabs. */}
      <nav className="glass fixed inset-x-4 bottom-[calc(10px+env(safe-area-inset-bottom))] z-30 rounded-[26px] p-1.5 shadow-lift md:hidden">
        <div className="relative grid grid-cols-4">
          <span className="absolute inset-y-0 left-0 w-1/4 rounded-[20px] bg-ink transition-transform duration-300 ease-[cubic-bezier(.2,.8,.2,1)]"
                style={{ transform: `translateX(${current * 100}%)` }} />
          {NAV.map(({ path, label, icon: Icon }, i) => (
            <button key={path} onClick={() => go(path)} aria-current={i === current ? 'page' : undefined}
                    className={clsx('relative z-10 flex h-[52px] flex-col items-center justify-center gap-0.5 text-[11px] font-medium transition-colors duration-300',
                      i === current ? 'text-canvas' : 'text-ink-3 active:text-ink')}>
              <Icon size={20} strokeWidth={i === current ? 2.2 : 1.8} />{label}
            </button>
          ))}
        </div>
      </nav>
    </div>
  )
}

function SystemCard() {
  const health = useQuery({ queryKey: ['health'], queryFn: () => get<Health>('health') })
  const system = useQuery({ queryKey: ['system'], queryFn: () => get<System>('system') })
  const ok = (health.data?.checks.length ?? 0) === 0
  return (
    <button onClick={() => go('/dossier/systeem')} className="mt-auto rounded-card bg-surface p-4 text-left shadow-card transition-transform active:scale-[0.98]">
      <p className="flex items-center gap-2 text-[13px] font-medium">
        <span className={clsx('relative flex size-2', ok ? 'text-positive' : 'text-caution')}>
          <span className="absolute inline-flex size-full animate-ping rounded-full bg-current opacity-40" />
          <span className="relative inline-flex size-2 rounded-full bg-current" />
        </span>
        {ok ? 'Alles draait' : 'Aandacht nodig'}
      </p>
      <p className="mt-2 text-[12px] text-ink-3">Radar {relative(health.data?.last_scan?.at)} · volgende om 08:00</p>
      {system.data?.ai.configured && (
        <p className="mt-1 flex items-center gap-1.5 text-[12px] text-ink-3"><Sparkles size={12} className="text-accent" />AI · {system.data.ai.model}</p>
      )}
    </button>
  )
}
