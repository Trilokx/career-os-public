import { useSyncExternalStore } from 'react'

// Hash routing keeps the app a single static bundle served by the API, with deep links that survive reloads.
function current(): string {
  return window.location.hash.replace(/^#/, '') || '/'
}

export function go(path: string) {
  window.location.hash = path
  window.scrollTo({ top: 0 })
}

export function useRoute(): string {
  return useSyncExternalStore(
    (notify) => {
      window.addEventListener('hashchange', notify)
      return () => window.removeEventListener('hashchange', notify)
    },
    current,
  )
}
