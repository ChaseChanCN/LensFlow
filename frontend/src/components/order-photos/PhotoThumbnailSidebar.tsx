import type { PhotoAsset } from '@/api/photoCatalog'
import { useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'
import type { useOrderPhotoResources } from './useOrderPhotoResources'
import { usePhotoVisibility } from './useOrderPhotoResources'
import { OrderPhotoThumbnail } from './OrderPhotoThumbnail'
import { Button, EmptyState, ErrorState, LoadingState } from '@/components/ui'
import { imageErrorMessage } from '@/api/imageEdit'
import type { ThumbnailPool } from '@/components/photo-library/ThumbnailPool'
import type { DraftState } from '@/components/photo-editor/DraftSession'
import { catalogPosition } from './photoPosition'
import { useRenditionIndicators } from './useRenditionIndicators'

export function PhotoThumbnailSidebar({ resources, selected, selectedId, orderId, path, mediaEnabled, currentDraft }: {
  resources: ReturnType<typeof useOrderPhotoResources>; selected?: PhotoAsset; selectedId: number; orderId: number; path: (id: number) => string; mediaEnabled: boolean
  currentDraft?: DraftState
}) {
  const { catalog, pool, assets, invalid } = resources
  const scroll = useRef<HTMLElement>(null)
  const renditions = useRenditionIndicators(orderId, mediaEnabled)
  const positions = new Map(assets.map((photo, index) => [photo.id, catalogPosition(index, assets.length, !!catalog.hasNextPage)]))
  const readyPhotos = new Set(renditions.data?.filter(row => row.state === 'ready').map(row => row.photo_id))
  // The selected asset may be on a later page. Keep it reachable without fetching every page.
  const photos = selected && !assets.some(p => p.id === selected.id) ? [selected, ...assets] : assets
  const positioned = useRef(false)
  useEffect(() => {
    if (positioned.current || !selected) return
    const nav = scroll.current, item = nav?.querySelector('.is-selected')
    if (!nav || !item) return
    positioned.current = true
    const box = item.getBoundingClientRect(), viewport = nav.getBoundingClientRect()
    // Scroll only the thumbnail strip; never move the editing canvas/page.
    if (getComputedStyle(nav).flexDirection === 'row') {
      if (box.left < viewport.left || box.right > viewport.right) nav.scrollLeft += box.left - viewport.left - 10
    } else if (box.top < viewport.top || box.bottom > viewport.bottom) nav.scrollTop += box.top - viewport.top - 10
  }, [selected])
  return <aside className="photo-thumbnail-sidebar" aria-label="当前订单照片">
    <header><h2>订单照片</h2><p>{String(assets.length).padStart(2, '0')}{catalog.hasNextPage ? '+' : ''} 张</p></header>
    <nav ref={scroll} className="photo-thumbnail-scroll" aria-label="切换编辑照片" tabIndex={0}>
      {invalid ? <ErrorState title="图库照片归属无效" /> : <>
        {photos.map(photo => <SidebarPhoto key={photo.id} photo={photo} selected={photo.id === selectedId} pool={pool} to={path(photo.id)} mediaEnabled={mediaEnabled}
          position={positions.get(photo.id) ?? `#${photo.id}`}
          status={photo.id === selectedId && currentDraft?.dirty ? currentDraft.status === 'saving' ? '草稿保存中' : '草稿未保存'
            : readyPhotos.has(photo.id) ? '已有成品' : undefined} />)}
        {catalog.isPending && <LoadingState label="正在加载订单照片" />}
        {catalog.isError && <ErrorState title={imageErrorMessage(catalog.error)} onRetry={() => { void catalog.refetch() }} />}
        {!photos.length && !catalog.isPending && <EmptyState title="暂无可编辑照片" />}
        {catalog.hasNextPage && <div className="photo-thumbnail-more">
          {catalog.isFetchNextPageError && <p role="alert">后续照片加载失败</p>}
          <Button variant="plain" size="sm" loading={catalog.isFetchingNextPage} disabled={catalog.isFetchingNextPage}
            onClick={() => { void catalog.fetchNextPage() }}>加载更多照片</Button>
        </div>}
      </>}
    </nav>
  </aside>
}

function SidebarPhoto({ photo, selected, pool, to, mediaEnabled, position, status }: {
  photo: PhotoAsset; selected: boolean; pool: ThumbnailPool; to: string; mediaEnabled: boolean; position: string; status?: string
}) {
  const { ref, visible } = usePhotoVisibility()
  return <div ref={ref} title={photo.filename} className={`photo-thumbnail-item${selected ? ' is-selected' : ''}`}>
    {visible && mediaEnabled ? <OrderPhotoThumbnail photo={photo} pool={pool} to={to} selected={selected} size={256} /> : <div className="order-photo-preview"><Link to={to} preventScrollReset aria-label={`编辑 ${photo.filename}`} aria-current={selected ? 'page' : undefined}><span className="order-photo-placeholder">{mediaEnabled ? '等待加载' : '优先加载编辑预览'}</span></Link></div>}
    <div className="photo-thumbnail-caption"><span>{selected && <span className="photo-current-dot" aria-hidden="true">● </span>}{position}</span>
      <span className="photo-thumbnail-state" title={status}>{status}</span></div>
  </div>
}
