import { Link, useNavigate } from 'react-router-dom'
import type { PhotoAsset } from '@/api/photoCatalog'
import { imageErrorMessage } from '@/api/imageEdit'
import { Button, EmptyState, ErrorState, LoadingState } from '@/components/ui'
import type { OrderStatus } from '@/types'
import type { ThumbnailPool } from '@/components/photo-library/ThumbnailPool'
import { PhotoUploadControl } from './PhotoUploadControl'
import { useOrderPhotoResources, usePhotoVisibility } from './useOrderPhotoResources'
import { OrderPhotoThumbnail } from './OrderPhotoThumbnail'
import { PhotoAnalysisSummary } from './PhotoAnalysisSummary'
import './order-photos.css'

export function OrderPhotoManager({ orderId, status, navigation = 'default', readOnly = false }: { orderId: number; status: OrderStatus; navigation?: 'default' | 'workflow'; readOnly?: boolean }) {
  const navigate = useNavigate()
  const { catalog, pool, assets, invalid } = useOrderPhotoResources(orderId)
  return <section id="order-photos" className="order-photo-manager" aria-labelledby="order-photo-heading">
    <h2 id="order-photo-heading">照片管理</h2>
    {!readOnly && <PhotoUploadControl orderId={orderId} header="上传照片" compact={navigation === 'workflow'} />}
    <div className="order-photo-entry">
      {!readOnly && <Button variant={navigation === 'workflow' ? 'gray' : 'tinted'} density={navigation === 'workflow' ? 'compact' : undefined} disabled={!assets.length || invalid} onClick={() => navigate(`/orders/${orderId}/photos/${assets[0].id}/edit?from=order`)}
        leftIcon={<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><path d="M4 7h16M4 17h16M8 4v6m8 4v6" /><circle cx="8" cy="7" r="2"/><circle cx="16" cy="17" r="2"/></svg>}>进入修图</Button>}
      {navigation === 'default' && <Link className="workspace-text-action" to={`/orders/${orderId}/delivery-library`}>查看交付库 →</Link>}
    </div>
    <div className="order-photo-gallery-heading"><h3>订单图库 <span>{assets.length > 0 ? `· ${assets.length}${catalog.hasNextPage ? '+' : ''}` : ''}</span></h3>
      {navigation === 'default' && <><Link to={`/orders/${orderId}/library`}>筛选与标记 →</Link><Link to={`/orders/${orderId}/analysis`}>分析复核 →</Link></>}</div>
    {invalid ? <ErrorState title="图库照片归属无效" /> : catalog.isPending ? <LoadingState label="正在加载订单图库" />
      : catalog.isError && !assets.length ? <ErrorState title={imageErrorMessage(catalog.error)} onRetry={() => { void catalog.refetch() }} />
        : !assets.length ? <EmptyState title="暂无照片" description="上传 JPEG 照片后，缩略图与真实分析结果会显示在这里。" />
          : <div className="order-photo-grid">{assets.map(photo => <GalleryPhoto key={photo.id} photo={photo} pool={pool} analyzing={status === 'ANALYZING'} readOnly={readOnly} />)}</div>}
    {catalog.hasNextPage && <div className="order-photo-more">
      {catalog.isFetchNextPageError && <p role="alert">后续照片加载失败，已加载的照片仍可使用。</p>}
      <Button variant="plain" loading={catalog.isFetchingNextPage} disabled={catalog.isFetchingNextPage}
        onClick={() => { void catalog.fetchNextPage() }}>{catalog.isFetchNextPageError ? '重试加载更多照片' : '加载更多照片'}</Button>
    </div>}
  </section>
}

function GalleryPhoto({ photo, pool, analyzing, readOnly }: { photo: PhotoAsset; pool: ThumbnailPool; analyzing: boolean; readOnly: boolean }) {
  const { ref, visible } = usePhotoVisibility()
  return <article className="order-photo-card" aria-label={`照片 ${photo.filename}`}>
    <div ref={ref}>
      {visible ? <OrderPhotoThumbnail photo={photo} pool={pool} to={readOnly ? undefined : `/orders/${photo.orderId}/photos/${photo.id}/edit?from=order`} />
        : <div className="order-photo-preview">{readOnly ? <span className="order-photo-placeholder">等待加载缩略图</span> : <Link aria-label={`编辑 ${photo.filename}`} to={`/orders/${photo.orderId}/photos/${photo.id}/edit?from=order`}><span className="order-photo-placeholder">等待加载缩略图</span></Link>}</div>}
    </div>
    <div className="order-photo-caption"><h4 title={photo.filename}>{photo.filename}</h4><span>#{photo.id}</span></div>
    <PhotoAnalysisSummary photoId={photo.id} orderId={photo.orderId} analyzing={analyzing} visible={visible} />
  </article>
}
