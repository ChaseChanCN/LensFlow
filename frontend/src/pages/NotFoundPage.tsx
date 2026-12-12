import { Link } from 'react-router-dom'
import { PublicShell } from '@/components/material/PublicShell'

export function NotFoundPage() {
  return (
    <PublicShell><main className="material-not-found flex flex-col items-center justify-center px-6">
      <p aria-hidden="true" className="text-display-xl font-bold tracking-tight text-label-muted">404</p>
      <h1 className="mt-4 text-heading-sm font-semibold text-label">页面不存在</h1>
      <Link to="/" className="material-public-action mt-6">返回首页</Link>
    </main></PublicShell>
  )
}
