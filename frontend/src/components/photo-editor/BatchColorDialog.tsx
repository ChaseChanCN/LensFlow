import { useEffect, useRef, useState } from 'react'
import { Button, Modal } from '@/components/ui'
import type { PhotoAsset } from '@/api/photoCatalog'
import type { ImageEdits } from '@/utils/imageEdit'
import { applyBatchColor, undoBatchColor, type AppliedBatchColor, type BatchColorResult } from './batchColorEdits'

export interface BatchColorTargets {
  photos: readonly Pick<PhotoAsset, 'id' | 'orderId' | 'filename' | 'mimeType'>[]
  loading?: boolean
  hasMore?: boolean
  nextError?: boolean
  loadMore: () => void
}

function applied(result?: BatchColorResult): result is AppliedBatchColor {
  return result?.status === 'applied' || result?.status === 'undo-failed'
}

function resultLabel(result?: BatchColorResult) {
  switch (result?.status) {
    case 'applied': return '已应用'
    case 'unchanged': return '参数相同'
    case 'undone': return '已撤销'
    case 'failed': return result.message
    case 'undo-failed': return `撤销未完成 · ${result.message}`
    default: return ''
  }
}

export function BatchColorDialog({ targets, orderId, activeId, source, onClose }: {
  targets: BatchColorTargets; orderId: number; activeId: number
  source: { name: string; photoId: number; edit: ImageEdits }; onClose: () => void
}) {
  const photos = targets.photos.filter(photo => photo.orderId === orderId && photo.mimeType === 'image/jpeg'
    && photo.id !== activeId && photo.id !== source.photoId)
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [results, setResults] = useState<Map<number, BatchColorResult>>(new Map())
  const [job, setJob] = useState<{ label: string; completed: number; total: number }>()
  const [notice, setNotice] = useState('')
  const working = useRef<AbortController | null>(null)
  const stop = useRef(false)
  useEffect(() => () => working.current?.abort(), [])
  const eligible = photos.filter(photo => !applied(results.get(photo.id)))
  const chosen = eligible.filter(photo => selected.has(photo.id)).map(photo => photo.id)
  const allSelected = eligible.length > 0 && chosen.length === eligible.length
  const reversible = [...results].filter((entry): entry is [number, AppliedBatchColor] => applied(entry[1]))
  const failures = [...results.values()].filter(result => result.status === 'failed' || result.status === 'undo-failed').length
  const changed = [...results.values()].filter(result => result.status === 'applied').length
  const unchanged = [...results.values()].filter(result => result.status === 'unchanged').length
  const undone = [...results.values()].filter(result => result.status === 'undone').length

  const run = async (label: string, ids: readonly number[], operation: (id: number, signal: AbortSignal) => Promise<BatchColorResult>) => {
    if (working.current || !ids.length) return
    const controller = new AbortController()
    working.current = controller
    stop.current = false
    setNotice('')
    setJob({ label, completed: 0, total: ids.length })
    let completed = 0
    try {
      for (const id of ids) {
        if (stop.current || controller.signal.aborted) break
        const result = await operation(id, controller.signal)
        if (controller.signal.aborted) break
        completed++
        setResults(previous => new Map(previous).set(id, result))
        if (result.status === 'applied' || result.status === 'unchanged') {
          setSelected(previous => { const next = new Set(previous); next.delete(id); return next })
        }
        setJob({ label, completed, total: ids.length })
      }
      if (!controller.signal.aborted && completed < ids.length) setNotice(`已停止，剩余 ${ids.length - completed} 张未处理。`)
    } finally {
      if (working.current === controller) working.current = null
      if (!controller.signal.aborted) setJob(undefined)
    }
  }

  return <Modal title="批量粘贴调色" isOpen onClose={() => { if (!working.current) onClose() }}
    closeOnBackdrop={!job} closeOnEsc={!job} footer={<div className="photo-batch-actions">
      {job ? <Button type="button" size="sm" variant="gray" onClick={() => { stop.current = true; setNotice('当前照片处理完后停止。') }}>停止剩余</Button>
        : <Button type="button" size="sm" variant="plain" onClick={onClose}>关闭</Button>}
      {!job && reversible.length > 0 && <Button type="button" size="sm" variant="gray" onClick={() => {
        const saved = new Map(reversible)
        void run('正在撤销', [...saved.keys()], (id, signal) => undoBatchColor(saved.get(id)!, signal))
      }}>撤销本次批量</Button>}
      <Button type="button" size="sm" variant="tinted" disabled={!!job || !chosen.length}
        onClick={() => { void run('正在粘贴', chosen, (id, signal) => applyBatchColor(id, source.edit, signal)) }}>
        {failures && chosen.length ? `重新核对并应用 ${chosen.length} 张` : `应用至 ${chosen.length} 张`}
      </Button>
    </div>}>
    <div className="photo-batch-summary">
      <p>调色来源 <strong>{source.name}</strong></p>
      <p>将替换所选照片的全局调色。每张照片保留自己的构图和局部蒙版。</p>
    </div>
    <div className="photo-batch-select">
      <label><input type="checkbox" checked={allSelected} disabled={!!job || !eligible.length}
        onChange={() => setSelected(new Set(allSelected ? [] : eligible.map(photo => photo.id)))} /> 全选已加载照片</label>
      <span>已选 {chosen.length} 张</span>
    </div>
    {photos.length > 0 ? <ul className="photo-batch-list" aria-label="目标照片">
      {photos.map(photo => {
        const result = results.get(photo.id)
        return <li key={photo.id}>
          <label title={photo.filename}><input type="checkbox" checked={selected.has(photo.id)}
            disabled={!!job || applied(result)} onChange={() => setSelected(previous => {
              const next = new Set(previous)
              if (next.has(photo.id)) next.delete(photo.id); else next.add(photo.id)
              return next
            })} /><span>{photo.filename}</span></label>
          {result && <span className="photo-batch-result" data-result={result.status}>{resultLabel(result)}</span>}
        </li>
      })}
    </ul> : <p>{targets.loading ? '正在读取目标照片…' : '当前列表没有其他可编辑的 JPEG 照片。'}</p>}
    {targets.hasMore && <Button type="button" density="compact" variant="plain" loading={targets.loading}
      disabled={!!job || targets.loading} onClick={targets.loadMore}>{targets.nextError ? '重试加载照片' : '加载更多照片'}</Button>}
    <p className="photo-batch-progress" role="status">
      {job ? `${job.label} ${job.completed}/${job.total}` : results.size > 0
        ? `已应用 ${changed} 张 · 参数相同 ${unchanged} 张 · 已撤销 ${undone} 张 · 未完成 ${failures} 张` : ''}
      {notice && <> {notice}</>}
    </p>
  </Modal>
}
