import { useSyncExternalStore } from 'react'

export type Theme = 'system' | 'light' | 'dark'
const listeners = new Set<() => void>()
const media = window.matchMedia('(prefers-color-scheme: dark)')

function read(): Theme {
  try { const t = localStorage.getItem('theme'); return t === 'light' || t === 'dark' ? t : 'system' } catch { return 'system' }
}

/** What is actually on screen: the chosen theme, or the system's when none is chosen. */
export function resolved(theme: Theme = read()): 'light' | 'dark' {
  return theme === 'system' ? (media.matches ? 'dark' : 'light') : theme
}

function apply(theme: Theme) {
  const root = document.documentElement
  if (theme === 'system') delete root.dataset.theme
  else root.dataset.theme = theme
  // The browser chrome and the iOS status bar follow the page.
  document.querySelectorAll('meta[name="theme-color"]').forEach((m) => m.setAttribute('content', resolved(theme) === 'dark' ? '#09090b' : '#f1f1f6'))
}

export function setTheme(theme: Theme) {
  try { if (theme === 'system') localStorage.removeItem('theme'); else localStorage.setItem('theme', theme) } catch { /* private mode */ }
  apply(theme)
  listeners.forEach((l) => l())
}

media.addEventListener('change', () => { if (read() === 'system') { apply('system'); listeners.forEach((l) => l()) } })
apply(read())

export function useTheme(): [Theme, 'light' | 'dark'] {
  const theme = useSyncExternalStore((cb) => { listeners.add(cb); return () => listeners.delete(cb) }, read)
  return [theme, resolved(theme)]
}
