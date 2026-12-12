import { Button, Icon, Spinner } from '@/components/ui'
import type { DraftSession, DraftState } from './DraftSession'

const LABELS = { loading: '正在读取草稿', 'load-error': '草稿加载失败', saved: '草稿已保存', dirty: '草稿有未保存更改',
  saving: '草稿保存中', error: '草稿保存失败', 'revision-conflict': '版本冲突', 'source-conflict': '原图冲突' }
export function DraftStatus({ state, session, compact = false }: { state: DraftState; session: DraftSession; compact?: boolean }) {
  const pending = state.status === 'loading' || state.status === 'saving'
  const failed = ['error', 'load-error', 'revision-conflict', 'source-conflict'].includes(state.status)
  const time = state.updated_at && state.status === 'saved' ? new Date(state.updated_at).toLocaleString() : undefined
  return <section className="photo-editor-draft" aria-label="草稿保存状态" data-state={state.status}>
    <p role="status" aria-live="polite" title={time ? `草稿保存于 ${time}` : LABELS[state.status]}>
      {pending ? <Spinner size="sm" color="current" decorative /> : <Icon name={failed ? 'warning' : state.status === 'saved' ? 'check' : 'pending'} />}
      <span>{LABELS[state.status]}{!compact && time ? ` · ${new Date(state.updated_at!).toLocaleTimeString()}` : ''}</span>
    </p>
    {state.error && <p role="alert">{state.error}</p>}
    {(state.status === 'error' || state.status === 'load-error') && <Button size="sm" density="compact" variant="plain" onClick={session.retry}>重试草稿</Button>}
    {state.status === 'revision-conflict' && <div className="flex flex-wrap gap-2">
      <Button size="sm" density="compact" variant="gray" onClick={session.reloadRemote}>加载远端并替换本地修改</Button>
      <Button size="sm" density="compact" variant="plain" onClick={session.overwriteRemote}>用本地参数保存到最新版本</Button>
    </div>}
  </section>
}
