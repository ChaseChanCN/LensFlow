import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { getRendition, listRenditions, renditionPending, saveRendition, type PhotoRendition } from '@/api/photoRenditions'
import { imageErrorMessage } from '@/api/imageEdit'
import { editsKey } from '@/utils/imageEdit'
import { useAuthStore } from '@/stores/auth'
import { Button, Icon } from '@/components/ui'
import type { DraftSession, DraftState } from './DraftSession'

export function SaveRenditionButton({ orderId, photoId, draft, session, disabled, draftStatus }: {
  orderId: number; photoId: number; draft: DraftState; session: DraftSession; disabled: boolean; draftStatus?: ReactNode
}) {
  const userId = useAuthStore(s => s.user?.id)
  const client = useQueryClient()
  const [job, setJob] = useState<PhotoRendition>()
  const [phase, setPhase] = useState<'draft' | 'request'>()
  const [error, setError] = useState('')
  const controller = useRef<AbortController | null>(null)
  const requestId = useRef<{ id: string; revision: number; hash: string } | undefined>(undefined)
  useEffect(() => () => { controller.current?.abort() }, [])
  const versions = useQuery({ queryKey: ['renditions', userId, orderId, photoId],
    queryFn: ({ signal }) => listRenditions(orderId, signal, photoId), enabled: draft.ready, retry: false })
  const current = versions.data?.find(row => row.draft_revision === draft.revision && row.source_sha256 === draft.source_sha256 && editsKey(row.parameters) === editsKey(draft.parameters))
  const candidate = renditionPending(job) ? job : renditionPending(current) ? current : job
  const poll = useQuery({ queryKey: ['rendition', userId, orderId, candidate?.id],
    queryFn: ({ signal }) => getRendition(orderId, candidate!.id, signal), enabled: renditionPending(candidate), retry: false,
    refetchInterval: q => renditionPending(q.state.data ?? candidate) ? 600 : false })
  const record = poll.data && (!candidate || Date.parse(poll.data.updated_at) >= Date.parse(candidate.updated_at)) ? poll.data : candidate ?? current
  const saved = !draft.dirty && record?.state === 'ready' && record.draft_revision === draft.revision
    && record.source_sha256 === draft.source_sha256 && editsKey(record.parameters) === editsKey(draft.parameters)
  const busy = !!phase || renditionPending(record)
  const save = async () => {
    if (controller.current) return
    const owned = new AbortController(); controller.current = owned
    setError(''); setPhase('draft')
    try {
      const confirmed = await session.ensureSaved()
      if (owned.signal.aborted) return
      if (requestId.current?.revision !== confirmed.revision || requestId.current.hash !== confirmed.source_sha256) {
        requestId.current = { id: crypto.randomUUID(), revision: confirmed.revision, hash: confirmed.source_sha256 }
      }
      setPhase('request')
      const result = await saveRendition(orderId, photoId, { request_id: requestId.current.id,
        expected_revision: confirmed.revision, expected_source_sha256: confirmed.source_sha256 }, owned.signal)
      if (owned.signal.aborted) return
      setJob(result)
      client.setQueryData(['rendition', userId, orderId, result.id], result)
      // A different acknowledged revision is a new user operation. Repeated
      // uncertain requests retain the ID, while the DB also deduplicates drafts.
      requestId.current = undefined
      void client.invalidateQueries({ queryKey: ['renditions', userId, orderId] })
    } catch (caught) { if (!owned.signal.aborted) setError(imageErrorMessage(caught)) }
    finally { if (!owned.signal.aborted) { setPhase(undefined); controller.current = null } }
  }
  const message = phase === 'draft' ? '正在保存草稿…' : phase === 'request' ? '正在提交生成请求…'
    : record?.state === 'queued' ? '生成请求已排队' : record?.state === 'generating' ? '正在生成全尺寸成品…'
      : record?.state === 'storing' ? '正在存入交付库…' : saved ? `已保存至交付库 · 版本 V${record!.version_no}`
        : record?.state === 'failed' ? `成品保存失败（${record.failure_code ?? '未知原因'}），可重试`
          : draft.dirty ? '当前修改尚未保存' : '当前调整尚未生成成品'
  return <div className="rendition-save">
    <div className="rendition-save-controls">
      {draftStatus}
      <Button variant="tinted" size="sm" density="compact" disabled={disabled || !draft.ready || saved || busy} loading={busy}
        onClick={() => { void save() }} leftIcon={<Icon name="cloudSave" />}>保存至交付库</Button>
      <Link className="workbench-library-link" to={`/orders/${orderId}/delivery-library`} preventScrollReset>查看交付库 →</Link>
    </div>
    <p className="rendition-save-feedback" title={message} role={record?.state === 'failed' ? 'alert' : 'status'}>{message}</p>
    {(error || poll.isError || versions.isError) && <p role="alert">{error || imageErrorMessage(poll.error ?? versions.error)}
      {poll.isError && <Button size="sm" variant="plain" onClick={() => { void poll.refetch() }}>重新检查保存状态</Button>}</p>}
  </div>
}
