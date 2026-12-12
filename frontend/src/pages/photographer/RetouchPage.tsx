import { useState, useRef } from 'react'
import { useQuery, useMutation, useQueryClient, useIsMutating } from '@tanstack/react-query'
import { useParams, useNavigate, useSearchParams } from 'react-router-dom'
import { orderReturn, businessReturnLabel } from '@/utils/businessNavigation'
import { getOrder, updateOrderStatus } from '@/api/orders'
import { hasOrderPhotoWriteAccess } from '@/api/business'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { useAuthStore } from '@/stores/auth'
import {
  listRetouchTasks,
  uploadRetouchVersion,
  listRetouchVersions,
  listFeedback,
  type RetouchTask,
  type RetouchVersion,
  type RetouchFeedback,
} from '@/api/retouch'
import { Layout } from '@/components/Layout'
import { extractErrorMessage } from '@/api/auth'
import { LargeTitle, ListGroup, ListItem, Button, StatusBadge, EmptyState, LoadingState, ErrorState, Spinner } from '@/components/ui'

const TASK_STATUS_MAP: Record<string, string> = {
  pending: 'pending', in_progress: 'analyzing', preview_uploaded: 'confirmed',
  confirmed: 'completed', rejected: 'cancelled',
}

export function RetouchPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [search] = useSearchParams()
  const orderId = Number(id)
  const userId = useAuthStore(state => state.user?.id)
  const business = useBusinessSession()
  const client = useQueryClient()
  const uploads = useIsMutating({ mutationKey: ['retouch-upload', orderId] })
  const order = useQuery({
    queryKey: ['order', id, userId],
    queryFn: () => getOrder(orderId),
    enabled: Number.isSafeInteger(orderId) && orderId > 0 && business.isSuccess,
  })

  const { data: tasks, isLoading, isError, isFetching, refetch } = useQuery({
    queryKey: ['retouch-tasks', id],
    queryFn: () => listRetouchTasks(orderId),
    enabled: !!id,
  })
  const publish = useMutation({
    mutationFn: () => updateOrderStatus(orderId, 'WAITING_CLIENT_CONFIRM', 'upload_preview'),
    onSuccess: (value) => {
      if (value.id === orderId) client.setQueryData(['order', id, userId], value)
      void client.invalidateQueries({ queryKey: ['order', id] })
      void client.invalidateQueries({ queryKey: ['order-timeline', id] })
      void client.invalidateQueries({ queryKey: ['orders'] })
    },
    onError: () => {
      void client.invalidateQueries({ queryKey: ['order', id] })
      void refetch()
    },
  })
  const canPublish = !business.isError && !order.isError && order.data?.id === orderId
    && order.data.status === 'RETOUCHING' && hasOrderPhotoWriteAccess(business.data, order.data)
  const allPreviewsReady = !!tasks?.length && tasks.every(task =>
    task.order_id === orderId && ['preview_uploaded', 'confirmed'].includes(task.status))

  if (isLoading) {
    return <Layout><LoadingState label="正在加载修图任务" /></Layout>
  }

  return (
    <Layout title="LensFlow">
      <LargeTitle
        title="修图协作"
        subtitle={`订单 #${orderId}`}
        action={
          <Button type="button" variant="plain" onClick={() => navigate(orderReturn(search.get('returnTo'), orderId))}>← {businessReturnLabel(orderReturn(search.get('returnTo'), orderId))}</Button>
        }
      />

      {isError ? <ErrorState title="修图任务加载失败" onRetry={() => { void refetch() }} /> : tasks && tasks.length > 0 ? (
        <>
          {tasks.map((task) => (
            <RetouchTaskSection key={task.id} task={task} publishing={publish.isPending} />
          ))}

          {canPublish && <div className="space-y-2 px-4 py-3">
            {!allPreviewsReady && <p className="text-label-muted">请先为每个修图任务上传可供审阅的预览。</p>}
            {publish.isError && <p role="alert">{extractErrorMessage(publish.error)}</p>}
            <Button loading={publish.isPending} disabled={!allPreviewsReady || isFetching || uploads > 0 || publish.isPending}
              onClick={() => publish.mutate()}>提交客户审阅</Button>
          </div>}
          {order.data?.id === orderId && order.data.status === 'WAITING_CLIENT_CONFIRM' &&
            <p role="status" className="px-4 py-3 text-label-muted">预览已提交，等待客户审阅。</p>}
        </>
      ) : (
        <ListGroup>
          <EmptyState title="暂无修图任务" description="选片完成后，修图任务会显示在这里。" />
        </ListGroup>
      )}
    </Layout>
  )
}

function RetouchTaskSection({ task, publishing }: { task: RetouchTask; publishing: boolean }) {
  const [error, setError] = useState('')
  const fileInputRef = useRef<HTMLInputElement>(null)
  const queryClient = useQueryClient()

  const { data: versions, isLoading: versionsLoading, isError: versionsError, refetch: refetchVersions } = useQuery({
    queryKey: ['retouch-versions', task.id],
    queryFn: () => listRetouchVersions(task.id),
  })

  const { data: feedbacks, isLoading: feedbacksLoading, isError: feedbacksError, refetch: refetchFeedback } = useQuery({
    queryKey: ['retouch-feedback', task.id],
    queryFn: () => listFeedback(task.id),
  })

  const uploadMutation = useMutation({
    mutationKey: ['retouch-upload', task.order_id],
    mutationFn: (file: File) => uploadRetouchVersion(task.id, file),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['retouch-versions', task.id] })
      queryClient.invalidateQueries({ queryKey: ['retouch-tasks'] })
      queryClient.invalidateQueries({ queryKey: ['order', String(task.order_id)] })
    },
    onError: (err) => setError(extractErrorMessage(err)),
  })

  return (
    <>
      <ListGroup header={`任务 #${task.id} · 照片 ${task.photo_id}`}>
        <ListItem title="状态" trailing={<StatusBadge status={TASK_STATUS_MAP[task.status] || 'neutral'} />} isLast />
      </ListGroup>

      {error && (
        <div role="alert" className="mx-4 mb-2 rounded-card bg-error-bg px-4 py-3 text-body-sm text-error-label">
          {error}
        </div>
      )}

      <>
        <ListGroup header="上传预览">
          <ListItem
            title="点击选择预览图"
            disabled={uploadMutation.isPending || publishing}
            aria-busy={uploadMutation.isPending}
            trailing={uploadMutation.isPending ? <Spinner decorative size="sm" /> : undefined}
            subtitle="支持 JPEG/PNG"
            onClick={() => fileInputRef.current?.click()}
            showChevron
            isLast
          />
        </ListGroup>
      </>
      <input
        ref={fileInputRef}
        type="file"
        aria-label={`选择任务 #${task.id} 预览图`}
        disabled={uploadMutation.isPending || publishing}
        accept="image/jpeg,.jpg,.jpeg,image/png,.png"
        onChange={(e) => {
          const file = e.target.files?.[0]
          if (file) { setError(''); uploadMutation.mutate(file); e.target.value = '' }
        }}
        className="hidden"
      />

      {versionsLoading && <LoadingState label="正在加载预览版本" />}
      {versionsError && <ErrorState title="预览版本加载失败" onRetry={() => { void refetchVersions() }} />}
      {versions && versions.length === 0 && <ListGroup header="预览版本"><EmptyState title="暂无预览版本" /></ListGroup>}
      {versions && versions.length > 0 && (
        <ListGroup header="预览版本">
          {versions.map((v: RetouchVersion, i) => (
            <ListItem
              key={v.id}
              title={`版本 v${v.version_no}`}
              subtitle={v.storage_key}
              trailing={new Date(v.uploaded_at).toLocaleString()}
              isLast={i === versions.length - 1}
            />
          ))}
        </ListGroup>
      )}

      {feedbacksLoading && <LoadingState label="正在加载客户反馈" />}
      {feedbacksError && <ErrorState title="客户反馈加载失败" onRetry={() => { void refetchFeedback() }} />}
      {feedbacks && feedbacks.length === 0 && <ListGroup header="客户反馈"><EmptyState title="暂无客户反馈" /></ListGroup>}
      {feedbacks && feedbacks.length > 0 && (
        <ListGroup header="客户反馈">
          {feedbacks.map((f: RetouchFeedback, i) => (
            <ListItem
              key={f.id}
              title={f.content}
              trailing={new Date(f.created_at).toLocaleString()}
              isLast={i === feedbacks.length - 1}
            />
          ))}
        </ListGroup>
      )}


    </>
  )
}
