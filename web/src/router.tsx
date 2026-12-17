import { lazy, Suspense } from 'react'
import type { ReactNode } from 'react'

const Landing = lazy(() => import('./landing/Landing'))

export function Router({ app }: { app: ReactNode }) {
  const path = location.pathname.replace(/\/+$/, '')
  if (path === '/app' || path.startsWith('/app/') || location.hash.startsWith('#/app')) return <>{app}</>
  return <Suspense fallback={null}><Landing /></Suspense>
}
