import { ORDER_STATUS_LABELS as STATUS_LABELS } from '@/utils/orderStatus'
import { useState, useRef } from 'react'
import { isAxiosError } from 'axios'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useParams, useNavigate, useSearchParams } from 'react-router-dom'
import {
  getDelivery,
  uploadDelivery,
  archiveOrder,
  downloadDelivery,
} from '@/api/deliveries'
import { getOrder } from '@/api/orders'
import { Layout } from '@/components/Layout'
import { extractErrorMessage } from '@/api/auth'
import { saveBlob } from '@/utils/download'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { hasOrderPhotoWriteAccess, hasOrderWriteAccess } from '@/api/business'
import { orderReturn, businessReturnLabel } from '@/utils/businessNavigation'
import { DeliveryRenditionPicker } from '@/components/delivery-library/DeliveryRenditionPicker'
import { LargeTitle, ListGroup, ListItem, Button, EmptyState, LoadingState, ErrorState, Spinner } from '@/components/ui'

export function DeliveryPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [search] = useSearchParams()
  const queryClient = useQueryClient()
  const [error, setError] = useState('')
  const fileInputRef = useRef<HTMLInputElement>(null)
  const business = useBusinessSession()

  const orderId = Number(id)

  const { data: order, isError: orderError, refetch: refetchOrder } = useQuery({
    queryKey: ['order', id],
    queryFn: () => getOrder(orderId),
    enabled: !!id,
  })
  const canManage = !business.isPending && !business.isError && hasOrderWriteAccess(business.data, order)
  const isPhotographer = !business.isPending && !business.isError && hasOrderPhotoWriteAccess(business.data, order)

  const { data: delivery, isLoading, isError, error: deliveryError, refetch } = useQuery({
    queryKey: ['delivery', id],
    queryFn: () => getDelivery(orderId),
    enabled: !!id,
    retry: false,
  })

  const deliveryMissing = isAxiosError(deliveryError) && deliveryError.response?.status === 404
  const preparingDelivery = isPhotographer && !isLoading && (!isError || deliveryMissing) && !delivery && order?.status === 'WAITING_DELIVERY'

  const downloadMutation = useMutation({
    mutationFn: () => downloadDelivery(delivery!.id),
    onSuccess: (blob) => saveBlob(blob, delivery!.filename),
    onError: (err) => setError(extractErrorMessage(err)),
  })

  const uploadMutation = useMutation({
    mutationFn: (file: File) => uploadDelivery(orderId, file),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['delivery', id] })
      queryClient.invalidateQueries({ queryKey: ['order', id] })
    },
    onError: (err) => setError(extractErrorMessage(err)),
  })

  const archiveMutation = useMutation({
    mutationFn: () => archiveOrder(orderId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['order', id] })
    },
    onError: (err) => setError(extractErrorMessage(err)),
  })

  return (
    <Layout title="LensFlow">
      <LargeTitle
        title="正式交付"
        subtitle={`订单 #${orderId}`}
        action={
          <Button type="button" variant="plain" onClick={() => { const path = orderReturn(search.get('returnTo'), orderId); navigate(path) }}>← {businessReturnLabel(orderReturn(search.get('returnTo'), orderId))}</Button>
        }
      />

      {error && (
        <div role="alert" className="mx-4 mb-2 rounded-card bg-error-bg px-4 py-3 text-body-sm text-error-label">
          {error}
        </div>
      )}

      {isLoading && <LoadingState label="正在加载交付" />}
      {isError && !deliveryMissing && <ErrorState title="交付加载失败" onRetry={() => { void refetch() }} />}
      {orderError && <ErrorState title="订单状态加载失败" onRetry={() => { void refetchOrder() }} />}

      {order && (
        <ListGroup header="订单状态">
          <ListItem title="当前状态" trailing={STATUS_LABELS[order.status] ?? order.status} isLast />
        </ListGroup>
      )}
      {order && !isLoading && !delivery && !preparingDelivery && (!isError || deliveryMissing) &&
        <ListGroup><EmptyState title="暂无交付成片" description="摄影师完成正式交付后，文件会显示在这里。" /></ListGroup>}

      {delivery && (
        <>
          <ListGroup header="成片信息">
            <ListItem title="文件名" trailing={delivery.filename} />
            <ListItem title="交付时间" trailing={new Date(delivery.delivered_at).toLocaleString()} isLast />
          </ListGroup>

          <div className="px-4 pt-4">
            <Button effect="metal" type="button" disabled={!canManage} loading={downloadMutation.isPending} onClick={() => { setError(''); downloadMutation.mutate() }}>下载成片</Button>
          </div>
        </>
      )}

      {preparingDelivery && (
        <>
        <DeliveryRenditionPicker key={orderId} orderId={orderId} onDelivered={() => {
          void queryClient.invalidateQueries({ queryKey: ['delivery', id] })
          void queryClient.invalidateQueries({ queryKey: ['order', id] })
          void queryClient.invalidateQueries({ queryKey: ['orders'] })
          void queryClient.invalidateQueries({ queryKey: ['rendition-orders'] })
        }} />
        <ListGroup header="或上传本地成片">
          <ListItem
            title="点击选择成片文件"
            disabled={uploadMutation.isPending}
            aria-busy={uploadMutation.isPending}
            trailing={uploadMutation.isPending ? <Spinner decorative size="sm" /> : undefined}
            subtitle="支持 JPEG/PNG/ZIP，最大 100MB"
            onClick={() => fileInputRef.current?.click()}
            showChevron
            isLast
          />
        </ListGroup>
        </>
      )}
      <input
        ref={fileInputRef}
        type="file"
        aria-label="选择交付成片"
        disabled={!isPhotographer || uploadMutation.isPending}
        accept="image/jpeg,.jpg,.jpeg,image/png,.png,.zip"
        onChange={(e) => {
          const file = e.target.files?.[0]
          if (file && isPhotographer) {
            setError('')
            uploadMutation.mutate(file)
            e.target.value = ''
          }
        }}
        className="hidden"
      />

      {canManage && delivery && order?.status === 'DELIVERED' && (
        <ListGroup header="归档">
          <ListItem
            title="归档订单"
            disabled={archiveMutation.isPending}
            aria-busy={archiveMutation.isPending}
            trailing={archiveMutation.isPending ? <Spinner decorative size="sm" /> : undefined}
            onClick={() => { setError(''); archiveMutation.mutate() }}
            isLast
          />
        </ListGroup>
      )}
    </Layout>
  )
}
