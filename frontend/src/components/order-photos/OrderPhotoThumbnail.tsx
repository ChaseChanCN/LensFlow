import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { PhotoAsset } from '@/api/photoCatalog'
import type { ThumbnailPool, ThumbnailSize } from '@/components/photo-library/ThumbnailPool'
import { useThumbnail } from '@/components/photo-library/useThumbnail'
import { Button } from '@/components/ui'

export function OrderPhotoThumbnail({ photo, pool, to, selected, size = 256 }: {
  photo: PhotoAsset; pool: ThumbnailPool; to?: string; selected?: boolean; size?: ThumbnailSize
}) {
  const state = useThumbnail(pool, photo.id, size)
  const [failedUrl, setFailedUrl] = useState<string>()
  const failed = state.status === 'error' || (!!state.url && state.url === failedUrl)
  const content = state.url && !failed ? <img src={state.url} alt={photo.filename} loading="lazy"
        onError={() => setFailedUrl(state.url)} /> : <span className="order-photo-placeholder" role="status">
        {failed ? state.error ?? '缩略图加载失败' : '正在加载缩略图'}
      </span>
  return <div className="order-photo-preview">
    {to ? <Link to={to} preventScrollReset aria-label={`编辑 ${photo.filename}`} aria-current={selected ? 'page' : undefined}>{content}</Link> : <div>{content}</div>}
    {failed && <Button size="sm" variant="plain" aria-label={`重试缩略图 ${photo.filename}`}
      onClick={() => pool.retry(photo.id, size, true)}>重试缩略图</Button>}
  </div>
}
