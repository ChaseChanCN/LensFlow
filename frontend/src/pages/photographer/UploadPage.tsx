import { useAuthStore } from '@/stores/auth'
import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useParams, useNavigate } from 'react-router-dom'
import { listPhotos, deletePhoto, type Photo } from '@/api/photos'
import { getOrder } from '@/api/orders'
import { Layout } from '@/components/Layout'
import { ORDER_STATUS_LABELS } from '@/utils/orderStatus'
import { orderContext } from '@/utils/businessNavigation'
import { PhotoUploadControl } from '@/components/order-photos/PhotoUploadControl'
import { extractErrorMessage } from '@/api/auth'
import { LargeTitle, ListGroup, ListItem, Button, Badge, EmptyState, LoadingState, ErrorState } from '@/components/ui'

export function UploadPage() {
  const isPhotographer=useAuthStore(state=>state.user?.role==='photographer')
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [error, setError] = useState('')

  const orderId = Number(id)

  const { data: order, isError: orderError, refetch: refetchOrder } = useQuery({
    queryKey: ['order', id],
    queryFn: () => getOrder(orderId),
    enabled: !!id,
  })

  const { data: photos, isLoading, isError, refetch } = useQuery({
    queryKey: ['photos', id],
    queryFn: () => listPhotos(orderId),
    enabled: !!id,
  })

  const deleteMutation = useMutation({
    mutationFn: (photoId: number) => deletePhoto(orderId, photoId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['photo-catalog'] })
      queryClient.invalidateQueries({ queryKey: ['photos', id] })
    },
    onError: (err) => setError(extractErrorMessage(err)),
  })

  const canDelete = order?.status === 'WAITING_UPLOAD' || order?.status === 'ANALYZING'

  return (
    <Layout title="LensFlow">
      <LargeTitle
        title="上传照片"
        subtitle={`订单 #${orderId}`}
        action={
          <Button type="button" variant="plain" onClick={() => navigate(orderContext(orderId))}>← 返回订单</Button>
        }
      />

      {order && (
        <ListGroup header="订单状态">
          <ListItem title="当前状态" trailing={<Badge>{ORDER_STATUS_LABELS[order.status] ?? order.status}</Badge>} isLast />
        </ListGroup>
      )}
      {orderError && <ErrorState title="订单状态加载失败" onRetry={() => { void refetchOrder() }} />}

      {isPhotographer && <div className="mx-4 mb-4"><Button variant="plain" onClick={() => navigate(`/orders/${id}/library`)}>照片图库</Button></div>}

      {error && (
        <div role="alert" className="mx-4 mb-2 rounded-card bg-error-bg px-4 py-3 text-body-sm text-error-label">
          {error}
        </div>
      )}

      <PhotoUploadControl orderId={orderId} />

      <ListGroup header={`已上传照片${photos ? ` (${photos.length})` : ''}`}>
        {isLoading ? (
          <LoadingState label="正在加载照片" />
        ) : isError ? (
          <ErrorState title="照片加载失败" onRetry={() => { void refetch() }} />
        ) : photos && photos.length > 0 ? (
          photos.map((photo: Photo, i) => (
            <ListItem
              key={photo.id}
              title={photo.filename}
              subtitle={`${photo.width && photo.height ? `${photo.width}×${photo.height} · ` : ''}${(photo.size_bytes / 1024).toFixed(0)} KB`}
              trailing={
                <div className="flex items-center gap-2">
                  <Button type="button" variant="tinted" size="sm" aria-label={`编辑 ${photo.filename}`}
                    onClick={() => navigate(`/orders/${orderId}/photos/${photo.id}/edit`)}>基础修图</Button>
                {canDelete ? (
                  <Button type="button" variant="destructive" size="sm" aria-label={`删除 ${photo.filename}`} disabled={deleteMutation.isPending} loading={deleteMutation.isPending && deleteMutation.variables === photo.id} onClick={() => { setError(''); deleteMutation.mutate(photo.id) }}>
                    删除
                  </Button>
                ) : null}
                </div>
              }
              isLast={i === photos.length - 1}
            />
          ))
        ) : (
          <EmptyState title="暂无照片" description="选择 JPEG 照片上传后，可查看分析结果。" />
        )}
      </ListGroup>

      {photos && photos.length > 0 && (
        <div className="px-4 pt-4">
          <Button effect="beam" onClick={() => navigate(`/orders/${orderId}/analysis`)}>查看分析结果</Button>
        </div>
      )}
    </Layout>
  )
}
