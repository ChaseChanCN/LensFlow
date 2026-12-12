import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { type PhotoRendition } from '@/api/photoRenditions'
import type { RenditionMediaPool } from './renditionMediaPool'
import { Button } from '@/components/ui'

export function RenditionThumbnail({ row, pool, onOpen }: { row: PhotoRendition; pool: RenditionMediaPool; onOpen: () => void }) {
  const root = useRef<HTMLDivElement>(null)
  const [visible, setVisible] = useState(typeof IntersectionObserver === 'undefined')
  useEffect(() => {
    if (!root.current || typeof IntersectionObserver === 'undefined') return
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), { rootMargin: '180px' })
    observer.observe(root.current)
    return () => observer.disconnect()
  }, [])
  return <div ref={root} className="rendition-photo-frame">
    {row.state !== 'ready' ? <span className="rendition-photo-pending">{row.state === 'failed' ? '成品尚未生成' : '等待成品生成'}</span>
      : visible ? <LoadedThumbnail row={row} pool={pool} onOpen={onOpen} /> : <span className="rendition-photo-pending">等待加载照片</span>}
  </div>
}
function LoadedThumbnail({ row, pool, onOpen }: { row: PhotoRendition; pool: RenditionMediaPool; onOpen: () => void }) {
  const { id, order_id } = row
  const subscribe = useCallback((listener: () => void) => pool.subscribe({ id, order_id }, listener), [pool, id, order_id])
  const snapshot = useCallback(() => pool.images.snapshot(row.id, 512), [pool, row.id])
  const state = useSyncExternalStore(subscribe, snapshot, snapshot)
  const [failedUrl, setFailedUrl] = useState<string>()
  const failed = state.status === 'error' || (!!state.url && state.url === failedUrl)
  return failed ? <div className="rendition-photo-failure" role="status"><p>{state.error ?? '成品缩略图解码失败'}</p>
    <Button density="compact" variant="gray" onClick={() => pool.images.retry(row.id, 512, true)}>重试缩略图</Button></div>
    : <button className="rendition-photo-open" onClick={onOpen} aria-label={`预览照片 ${row.photo_id} 成品 V${row.version_no}`}>
      {state.url ? <img src={state.url} alt={`照片 ${row.photo_id} 成品 V${row.version_no} 缩略图`} onError={() => setFailedUrl(state.url)} />
        : <span className="rendition-photo-pending">正在读取成品缩略图</span>}
    </button>
}
