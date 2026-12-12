import { useState } from 'react'
import { useParams, useNavigate, useLocation, useSearchParams } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Layout } from '@/components/Layout'
import { getBooking, updateBooking } from '@/api/bookings'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { hasBookingWriteAccess } from '@/api/business'
import { safeBusinessReturn, businessReturnLabel } from '@/utils/businessNavigation'
import { BookingConfirmation } from '@/components/business/BookingConfirmation'
import { useAuthStore } from '@/stores/auth'
import { extractErrorMessage } from '@/api/auth'
import { shootingPlanRows } from '@/utils/shootingPlan'
import { LargeTitle, ListGroup, ListItem, Button, Input, Select, Textarea, StatusBadge, EmptyState, LoadingState, ErrorState } from '@/components/ui'

export function BookingDetailPage() {
  const { id } = useParams()
  const userId = useAuthStore(state => state.user?.id)
  const token = useAuthStore(state => state.token)
  return <BookingDetail key={`${id}-${userId}-${token}`} />
}

function BookingDetail() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const location = useLocation()
  const [search] = useSearchParams()
  const returnTo = safeBusinessReturn(search.get('returnTo'), '/bookings')
  const queryClient = useQueryClient()
  const business = useBusinessSession()
  const bookingId = Number(id)
  const valid = Number.isSafeInteger(bookingId) && bookingId > 0

  const [editing, setEditing] = useState(false)
  const [error, setError] = useState('')
  const [form, setForm] = useState({
    shoot_type: '',
    preferred_date: '',
    contact_info: '',
    location: '',
    duration_hours: '',
    note: '',
  })

  const { data: booking, isLoading, isError, refetch } = useQuery({
    queryKey: ['booking', id, business.data?.user.id],
    queryFn: () => getBooking(bookingId),
    enabled: valid, retry: false,
  })

  const canEdit = hasBookingWriteAccess(business.data, booking)

  const startEdit = () => {
    if (!booking) return
    setForm({
      shoot_type: booking.shoot_type,
      preferred_date: booking.preferred_date || '',
      contact_info: booking.contact_info,
      location: booking.location || '',
      duration_hours: booking.duration_hours?.toString() || '',
      note: booking.note || '',
    })
    setEditing(true)
    setError('')
  }

  const updateMutation = useMutation({
    mutationFn: () =>
      canEdit && !isError ? updateBooking(bookingId, {
        ...(booking?.shoot_project_id ? {} : { shoot_type: form.shoot_type }),
        preferred_date: form.preferred_date || null,
        contact_info: form.contact_info,
        location: form.location || null,
        duration_hours: form.duration_hours ? Number(form.duration_hours) : null,
        note: form.note || null,
      }) : Promise.reject(new Error('预约状态或操作权限已变化，请重新读取。')),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['booking', id] })
      queryClient.invalidateQueries({ queryKey: ['bookings'] })
      setEditing(false)
    },
    onError: (err) => setError(extractErrorMessage(err)),
  })

  if (!valid) return <Layout><ErrorState title="预约地址无效" /></Layout>
  if (booking && booking.id !== bookingId) return <Layout><ErrorState title="预约响应与当前地址不一致" /></Layout>
  return (
    <Layout title="LensFlow">
      <LargeTitle
        title={`预约 #${bookingId}`}
        action={
          <Button type="button" variant="plain" onClick={() => navigate(returnTo)}>← {businessReturnLabel(returnTo)}</Button>
        }
      />

      {error && (
        <div role="alert" className="mx-4 mb-2 rounded-card bg-error-bg px-4 py-3 text-body-sm text-error-label">
          {error}
        </div>
      )}

      {isLoading && <LoadingState label="正在加载预约" />}
      {isError && <ErrorState title="预约加载失败" onRetry={() => { void refetch() }} />}
      {!isLoading && !isError && !booking && <EmptyState title="预约不存在" />}

      {editing && !canEdit && !isError && <p role="status" className="px-4 text-label-muted">预约状态或操作权限已变化，已停止编辑。请核对最新预约信息。</p>}
      {booking && !isError && (!editing || !canEdit) && (
        <>
          <ListGroup header="预约信息">
            <ListItem title="状态" trailing={<StatusBadge status={booking.status} />} />
            <ListItem title={booking.shoot_project_id ? '拍摄项目' : '拍摄类型'} trailing={booking.shoot_type} />
            {booking.shoot_project_category && <ListItem title="项目分类" trailing={booking.shoot_project_category} />}
            <ListItem title="期望日期" trailing={booking.preferred_date || '未指定'} />
            <ListItem title="拍摄地点" trailing={booking.location || '未指定'} />
            <ListItem title="拍摄时长" trailing={booking.duration_hours ? `${booking.duration_hours} 小时` : '未指定'} />
            <ListItem title="联系方式" trailing={booking.contact_info} isLast />
          </ListGroup>

          {booking.shoot_project_snapshot && (
            <ListGroup header="提交时的拍摄方案">
              {shootingPlanRows(booking.shoot_project_snapshot.plan).map(([label, value]) =>
                <ListItem key={label} title={label} trailing={value} />)}
              <ListItem title="怎么拍" subtitle={booking.shoot_project_snapshot.shooting_guide} />
              {booking.shoot_project_snapshot.delivery_notes &&
                <ListItem title="交付说明" subtitle={booking.shoot_project_snapshot.delivery_notes} />}
            </ListGroup>
          )}

          {booking.note && (
            <ListGroup header="备注">
              <ListItem title={booking.note} isLast />
            </ListGroup>
          )}

          {canEdit && (
            <ListGroup header="操作">
              <ListItem title="修改详情" onClick={startEdit} showChevron isLast />
            </ListGroup>
          )}
          <div className="px-4 py-4"><BookingConfirmation key={`${business.data?.user.id}:${booking.id}:${business.data?.company?.id}:${business.data?.company?.status}:${business.data?.membership?.role}:${business.data?.membership?.status}`} booking={booking} returnTo={location.pathname + location.search}
            onBookingChanged={fresh => queryClient.setQueryData(['booking', id, business.data?.user.id], fresh)} /></div>
        </>
      )}

      {booking && editing && canEdit && !isError && (
        <form onSubmit={(event) => { event.preventDefault(); setError(''); if (canEdit && !isError && !updateMutation.isPending) updateMutation.mutate() }}>
          <div className="px-4">
            <div className="overflow-hidden rounded-card bg-system-bg shadow-card">
              {booking.shoot_project_id ? <div className="border-b border-separator-opaque p-4">
                <p className="text-form-label font-medium">拍摄项目</p>
                <p className="mt-1 text-body-sm">{booking.shoot_type}</p>
              </div> : <div className="border-b border-separator-opaque p-4">
                <Select
                  label="拍摄类型" aria-label="拍摄类型" name="shoot_type"
                  value={form.shoot_type}
                  onChange={(e) => setForm({ ...form, shoot_type: e.target.value })}
                  variant="grouped"
                >
                  <option value="wedding">婚纱摄影</option>
                  <option value="portrait">人像写真</option>
                  <option value="family">家庭合影</option>
                  <option value="product">产品摄影</option>
                  <option value="event">活动记录</option>
                </Select>
              </div>}
              <div className="border-b border-separator-opaque p-4">
                <Input
                  type="date" label="期望日期"
                  aria-label="期望日期" name="preferred_date"
                  value={form.preferred_date}
                  onChange={(e) => setForm({ ...form, preferred_date: e.target.value })}
                  variant="grouped"
                />
              </div>
              <div className="border-b border-separator-opaque p-4">
                <Input
                  type="text"
                  label="拍摄地点" aria-label="拍摄地点" name="location"
                  value={form.location}
                  onChange={(e) => setForm({ ...form, location: e.target.value })}
                  placeholder="拍摄地点"
                  variant="grouped"
                />
              </div>
              <div className="border-b border-separator-opaque p-4">
                <Input
                  type="number"
                  step="0.5"
                  min="0.5"
                  label="拍摄时长（小时）" aria-label="拍摄时长（小时）" name="duration_hours"
                  value={form.duration_hours}
                  onChange={(e) => setForm({ ...form, duration_hours: e.target.value })}
                  placeholder="拍摄时长（小时）"
                  variant="grouped"
                />
              </div>
              <div className="p-4">
                <Input
                  type="text"
                  label="联系方式" aria-label="联系方式" name="contact_info"
                  value={form.contact_info}
                  onChange={(e) => setForm({ ...form, contact_info: e.target.value })}
                  placeholder="联系方式"
                  required
                  variant="grouped"
                />
              </div>
            </div>
          </div>

          <div className="px-4 pt-4">
            <Textarea
              label="备注" aria-label="备注" name="note"
              value={form.note}
              onChange={(e) => setForm({ ...form, note: e.target.value })}
              placeholder="备注"
              rows={3}
            />
          </div>

          <div className="flex gap-3 px-4 pt-4">
            <Button effect="beam" type="submit" loading={updateMutation.isPending}>
              保存修改
            </Button>
            <Button type="button" variant="gray" disabled={updateMutation.isPending} onClick={() => setEditing(false)}>
              取消编辑
            </Button>
          </div>
        </form>
      )}
    </Layout>
  )
}
