import { useAuthStore } from '@/stores/auth'
import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useParams, useNavigate, useSearchParams } from 'react-router-dom'
import { orderReturn, businessReturnLabel, withBusinessReturn } from '@/utils/businessNavigation'
import { getOrder, updateOrderStatus } from '@/api/orders'
import { hasOrderPhotoWriteAccess } from '@/api/business'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import {
  listPhotos,
  getAnalysis,
  reviewAnalysis,
  type Photo,
} from '@/api/photos'
import { Layout } from '@/components/Layout'
import { extractErrorMessage } from '@/api/auth'
import { LargeTitle, ListGroup, Button, Badge, EmptyState, LoadingState, ErrorState } from '@/components/ui'
import { AnalysisActivity } from '@/components/effects/EffectSurfaces'

const SUGGESTION_LABELS: Record<string, string> = {
  no_issue: '正常', need_review: '需复核', suggest_exclude: '建议剔除',
}

const RISK_TONE: Record<string, 'neutral' | 'warning' | 'error'> = {
  low: 'neutral', medium: 'warning', high: 'error',
}
const RISK_LABELS: Record<string, string> = { low: '低风险', medium: '中风险', high: '高风险' }

const DECISION_LABELS: Record<string, string> = {
  pending: '待定', keep: '保留', exclude: '剔除',
}

export function AnalysisResultPage() {
  const user = useAuthStore(state => state.user)
  const isPhotographer = user?.role === 'photographer'
  const business = useBusinessSession()
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [search] = useSearchParams()
  const queryClient = useQueryClient()
  const [error, setError] = useState('')
  const orderId = Number(id)
  const order = useQuery({
    queryKey: ['order', id, user?.id],
    queryFn: () => getOrder(orderId),
    enabled: isPhotographer && Number.isSafeInteger(orderId) && orderId > 0,
  })
  const canAdvance = !business.isError && !order.isError && order.data?.id === orderId
    && hasOrderPhotoWriteAccess(business.data, order.data)

  const { data: photos, isLoading, isError, refetch } = useQuery({
    queryKey: ['photos', id],
    queryFn: () => listPhotos(orderId),
    enabled: !!id,
  })

  const reviewMutation = useMutation({
    mutationFn: (params: { analysisId: number; decision: 'exclude' | 'keep' | 'pending' }) =>
      reviewAnalysis(params.analysisId, params.decision),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['photos', id] })
      queryClient.invalidateQueries({ queryKey: ['analysis'] })
    },
    onError: (err) => setError(extractErrorMessage(err)),
  })
  const startReview = useMutation({
    mutationFn: () => updateOrderStatus(orderId, 'WAITING_REVIEW', 'review_analysis'),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['order', id] })
      void queryClient.invalidateQueries({ queryKey: ['order-timeline', id] })
      void queryClient.invalidateQueries({ queryKey: ['orders'] })
    },
    onError: err => setError(extractErrorMessage(err)),
  })
  const returnTo = orderReturn(search.get('returnTo'), orderId)

  return (
    <Layout title="LensFlow" appearance="material">
      <LargeTitle
        title="AI 分析结果"
        subtitle={`订单 #${orderId}${photos?.length ? ' · ' + photos.length + ' 张照片' : ''}`}
        action={
          <Button type="button" variant="plain" onClick={() => navigate(returnTo)}>← {businessReturnLabel(returnTo)}</Button>
        }
      />

      {isPhotographer && <div className="mx-4 mb-4 flex flex-wrap gap-2">
        <Button variant="plain" onClick={() => navigate(`/orders/${id}/library`)}>照片图库</Button>
        {canAdvance && order.data?.status === 'ANALYZING' && !!photos?.length &&
          <Button loading={startReview.isPending} disabled={startReview.isPending} onClick={() => { setError(''); startReview.mutate() }}>进入人工复核</Button>}
        {canAdvance && order.data?.status === 'WAITING_REVIEW' &&
          <Button onClick={() => navigate(`/orders/${id}/selection`)}>准备选片集</Button>}
      </div>}

      {error && (
        <div role="alert" className="mx-4 mb-2 rounded-card bg-error-bg px-4 py-3 text-body-sm text-error-label">
          {error}
        </div>
      )}

      <div className="material-analysis-grid" data-photo-count={photos?.length ?? 0} aria-busy={isLoading}>
      {isLoading ? <div className="material-analysis-placeholder"><AnalysisActivity label="正在加载分析照片" /></div> : isError ? <ErrorState title="照片加载失败" onRetry={() => { void refetch() }} /> : photos && photos.length > 0 ? (
        photos.map((photo: Photo, index: number) => (
          <AnalysisSection
            key={photo.id}
            photo={photo}
            returnTo={returnTo}
            showActivity={index === 0}
            onReview={(analysisId, decision) => {
              setError('')
              reviewMutation.mutate({ analysisId, decision })
            }}
            isPending={reviewMutation.isPending}
            pendingDecision={reviewMutation.isPending && reviewMutation.variables?.analysisId ? reviewMutation.variables : undefined}
          />
        ))
      ) : (
        <ListGroup>
          <EmptyState title="暂无照片" description="上传照片后会显示 AI 分析结果。" action={{ label: '上传照片', onClick: () => navigate(`/orders/${orderId}/upload`) }} />
        </ListGroup>
      )}
      </div>
    </Layout>
  )
}

function AnalysisSection({
  photo,
  returnTo,
  onReview,
  isPending,
  pendingDecision,
  showActivity,
}: {
  photo: Photo
  returnTo: string
  onReview: (analysisId: number, decision: 'exclude' | 'keep' | 'pending') => void
  isPending: boolean
  pendingDecision?: { analysisId: number; decision: 'exclude' | 'keep' | 'pending' }
  showActivity: boolean
}) {
  const navigate = useNavigate()
  const { data: analysis, isLoading, isError, refetch } = useQuery({
    queryKey: ['analysis', photo.id],
    queryFn: () => getAnalysis(photo.id),
  })

  if (isLoading) {
    return (
      <ListGroup header={`#${photo.id} ${photo.filename}`}>
        {showActivity ? <AnalysisActivity label={`正在读取分析 ${photo.filename}`} /> : <LoadingState label={`正在读取分析 ${photo.filename}`} />}
      </ListGroup>
    )
  }
  if (isError) return <ListGroup header={`#${photo.id} ${photo.filename}`}><ErrorState title="分析结果加载失败" onRetry={() => { void refetch() }} /></ListGroup>
  if (!analysis) return <ListGroup header={`#${photo.id} ${photo.filename}`}><EmptyState title="暂无分析结果" /></ListGroup>

  const metrics = [
    ['清晰度', analysis.sharpness_score?.toFixed(1)],
    ['亮度', analysis.brightness_mean?.toFixed(1)],
    ['高光比例', percentage(analysis.highlight_ratio)],
    ['暗部比例', percentage(analysis.shadow_ratio)],
  ]
  return (
    <section className="material-analysis-photo" aria-label={`照片 ${photo.filename}`}>
      <header className="material-analysis-photo-heading">
        <div><h2>{photo.filename}</h2><p>照片 #{photo.id}</p></div>
        <Button variant="plain" size="sm" onClick={() => navigate(withBusinessReturn(`/orders/${photo.order_id}/photos/${photo.id}/edit?from=analysis`, returnTo))}>进入修图</Button>
      </header>
      <dl className="material-metrics">
        {metrics.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value ?? '—'}</dd></div>)}
      </dl>
      <dl className="material-analysis-findings">
        <div><dt>AI 建议</dt><dd>{SUGGESTION_LABELS[analysis.suggestion] || analysis.suggestion || '—'}</dd></div>
        <div><dt>风险等级</dt><dd><Badge tone={RISK_TONE[analysis.risk_level] || 'neutral'}>{RISK_LABELS[analysis.risk_level] || analysis.risk_level || '—'}</Badge></dd></div>
        <div><dt>复核状态</dt><dd>{analysis.reviewed ? DECISION_LABELS[analysis.final_decision] || analysis.final_decision : '未复核'}</dd></div>
      </dl>

      <div className="material-review-actions flex gap-2 px-4 pt-3 pb-2">
        <Button type="button" variant="tinted" size="sm" onClick={() => onReview(analysis.id, 'keep')} disabled={isPending} loading={pendingDecision?.analysisId === analysis.id && pendingDecision.decision === 'keep'}>
          保留
        </Button>
        <Button type="button" variant="destructive" size="sm" onClick={() => onReview(analysis.id, 'exclude')} disabled={isPending} loading={pendingDecision?.analysisId === analysis.id && pendingDecision.decision === 'exclude'}>
          剔除
        </Button>
        <Button type="button" variant="gray" size="sm" onClick={() => onReview(analysis.id, 'pending')} disabled={isPending} loading={pendingDecision?.analysisId === analysis.id && pendingDecision.decision === 'pending'}>
          待定
        </Button>
      </div>
    </section>
  )
}

function percentage(ratio: number | null | undefined) {
  return ratio == null ? undefined : `${(ratio * 100).toFixed(1)}%`
}
