import { libraryPath, lightTablePath, compareIds } from '@/utils/catalogFilters'
import { useCallback, useState } from 'react'
import { loadAsset } from '@/api/photoCatalog'
import { useQuery } from '@tanstack/react-query'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Layout } from '@/components/Layout'
import { PhotoWorkbench } from '@/components/photo-editor/PhotoWorkbench'
import { PhotoThumbnailSidebar } from '@/components/order-photos/PhotoThumbnailSidebar'
import { photoPosition } from '@/components/order-photos/photoPosition'
import { useOrderPhotoResources } from '@/components/order-photos/useOrderPhotoResources'
import { ErrorState } from '@/components/ui'
import { useAuthStore } from '@/stores/auth'
import { orderReturn, withBusinessReturn } from '@/utils/businessNavigation'
import '@/components/order-photos/order-photos.css'

export function PhotoEditorPage() {
  const { id, photoId } = useParams()
  const navigate = useNavigate()
  const [search] = useSearchParams()
  const user = useAuthStore(s => s.user)
  const orderId = Number(id), selectedId = Number(photoId)
  const [previewOrderId, setPreviewOrderId] = useState<number>()
  const previewReady = useCallback(() => setPreviewOrderId(orderId), [orderId])
  const valid = Number.isSafeInteger(orderId) && orderId > 0 && Number.isSafeInteger(selectedId) && selectedId > 0
  const allowed = user?.role === 'photographer'
  const resources = useOrderPhotoResources(orderId, 1)
  const query = useQuery({
    queryKey: ['photo-asset', user?.id, orderId, selectedId],
    queryFn: ({ signal }) => loadAsset(orderId, selectedId, signal), enabled: valid && allowed, retry: false,
  })
  let returnPath = `/orders/${orderId}/upload`, returnLabel = '← 返回照片', returnError: string | undefined
  if (search.get('from') === 'order') {
    returnPath = orderReturn(search.get('returnTo'), orderId)
    returnLabel = '← 返回订单'
  } else if (search.get('from') === 'analysis') {
    returnPath = withBusinessReturn(`/orders/${orderId}/analysis`, orderReturn(search.get('returnTo'), orderId))
    returnLabel = '← 返回分析'
  } else if (search.get('from') === 'library') {
    try {
      const comparison = search.get('compare')?.split(',') ?? []
      const pair = comparison.length === 2 ? compareIds(comparison[0], comparison[1]) : null
      if (search.has('compare') && !pair) throw Error('Invalid comparison context')
      returnPath = pair ? lightTablePath(orderId, pair, search.get('library') ?? '') : libraryPath(orderId, search.get('library') ?? '')
      returnLabel = pair ? '← 返回灯箱' : '← 返回图库'
    } catch {
      returnPath = `/orders/${orderId}/library`
      returnError = '返回地址中的筛选或比较条件无效'
    }
  }
  const photoPath = (nextId: number) => `/orders/${orderId}/photos/${nextId}/edit${search.size ? `?${search.toString()}` : ''}`
  const selected = query.data
  const matched = selected?.id === selectedId && selected.orderId === orderId
  return <Layout>
    {returnError && <p role="alert">{returnError}</p>}
    {!allowed ? <ErrorState title="仅订单摄影师可使用修图工作台"/> : !valid ? <ErrorState title="照片地址无效"/>
      : <PhotoWorkbench orderId={orderId} photo={{ id: selectedId }} filename={matched ? selected?.filename : undefined}
          position={photoPosition(resources.assets.map(photo => photo.id), selectedId, !!resources.catalog.hasNextPage)}
          metadataReady={!!matched} metadataError={query.error ?? (selected && !matched ? new Error('该订单中没有这张照片') : undefined)}
          onRetryMetadata={() => { void query.refetch() }} onReturn={() => navigate(returnPath, { preventScrollReset: true })} returnLabel={returnLabel}
          batchTargets={!resources.invalid ? { photos: resources.assets, hasMore: resources.catalog.hasNextPage,
            loading: resources.catalog.isPending || resources.catalog.isFetchingNextPage, nextError: resources.catalog.isFetchNextPageError,
            loadMore: () => { void resources.catalog.fetchNextPage() } } : undefined}
          onPreviewReady={previewReady} sidebar={draft => <PhotoThumbnailSidebar resources={resources} selected={matched ? selected : undefined}
            selectedId={selectedId} orderId={orderId} path={photoPath} mediaEnabled={previewOrderId === orderId} currentDraft={draft} />}/>
    }
  </Layout>
}
