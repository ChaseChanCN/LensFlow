import type { ReactNode } from 'react'
import './workspace-overview.css'

export function WorkspaceHeader({ title, description, meta, actions }: {
  title: string; description?: string; meta?: ReactNode; actions?: ReactNode
}) {
  return <header className="workspace-page-header">
    <div className="workspace-header-copy"><h1>{title}</h1>{description && <p>{description}</p>}{meta && <div className="workspace-header-meta">{meta}</div>}</div>
    {actions && <div className="workspace-header-actions">{actions}</div>}
  </header>
}
