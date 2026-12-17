import { lazy, Suspense, useEffect, useState } from 'react'
import type { ReactNode } from 'react'

const Landing = lazy(() => import('./landing/Landing'))
const inApp = () => {
  const path = location.pathname.replace(/\/+$/, '')
  return path === '/app' || path.startsWith('/app/') || location.hash.startsWith('#/app')
}

export function go(to: string) {
  history.pushState(null, '', to)
  scrollTo({ top: 0, behavior: 'instant' })
  dispatchEvent(new PopStateEvent('popstate'))
}

export function Router({ app }: { app: ReactNode }) {
  const [open, setOpen] = useState(inApp)
  useEffect(() => {
    const on = () => setOpen(inApp())
    addEventListener('popstate', on)
    return () => removeEventListener('popstate', on)
  }, [])
  if (open) return <>{app}</>
  return <Suspense fallback={null}><Landing /></Suspense>
}
