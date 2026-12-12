import { useEffect } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { listBookings } from '@/api/bookings'
import { useAuthStore } from '@/stores/auth'
import { Layout } from '@/components/Layout'
import { WorkspaceHeader } from '@/components/workspace/WorkspaceHeader'
import { ConsoleIcon } from '@/components/workspace/ConsoleIcon'
import { hasBookingWriteAccess } from '@/api/business'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { dashboardScope } from '@/utils/dashboardTasks'
import { dashboardBookingDate } from '@/utils/dashboardTasks'
import { withBusinessReturn, rememberBusinessList, businessListPosition } from '@/utils/businessNavigation'
import { Button, EmptyState, ErrorState, LoadingState, StatusBadge } from '@/components/ui'

const filters = [{ value: 'all', label: '全部' }, { value: 'pending', label: '待确认' }, { value: 'confirmed', label: '已确认' }, { value: 'cancelled', label: '已取消' }]
export function BookingsPage() {
  const user = useAuthStore(state => state.user)
  const business = useBusinessSession()
  const scope = dashboardScope(business.data, user?.id)
  const location = useLocation()
  const [search, setSearch] = useSearchParams()
  const filter = filters.find(value => value.value === search.get('status'))?.value ?? 'all'
  const query = useQuery({ queryKey: ['bookings', user?.id, 'list', scope?.key], queryFn: listBookings, enabled: !!scope && !business.isError, retry: false })
  const source = location.pathname + location.search
  useEffect(() => {
    if (!query.isSuccess) return
    const saved = businessListPosition(source)
    if (saved?.y) requestAnimationFrame(() => window.scrollTo({ top: saved.y }))
  }, [source, query.isSuccess])
  const visible = (query.data ?? []).filter(booking => scope && (booking.company_id === null ? booking.photographer_id === scope.userId : booking.company_id === scope.companyId && scope.companyId !== null && (scope.role === 'company_admin' || scope.role === 'staff' || booking.photographer_id === scope.userId || (booking.photographer_id === null && booking.status === 'pending'))))
  const bookings = visible.filter(booking => filter === 'all' || booking.status === filter)
  const changeFilter = (value: string) => {
    const next = new URLSearchParams(search)
    if (value === 'all') next.delete('status')
    else next.set('status', value)
    setSearch(next)
  }
  return <Layout><div className="workspace-redesign-page pro-bookings">
    <WorkspaceHeader title="预约管理" description={scope?.role === 'staff' ? '本公司预约 · 只读' : business.data?.company?.name}
      actions={<Button variant="plain" loading={query.isFetching} onClick={() => { void query.refetch() }}>刷新</Button>} />
    <div className="pro-filter-tabs mb-4" role="group" aria-label="预约状态筛选">{filters.map(item =>
      <Button key={item.value} variant="plain" density="compact" aria-pressed={filter === item.value} onClick={() => changeFilter(item.value)}>{item.label}</Button>)}</div>
    {query.isPending ? <LoadingState label="正在加载预约" /> : query.isError ? <ErrorState title="预约加载失败" onRetry={() => { void query.refetch() }} />
      : !visible.length ? <EmptyState title="暂无预约" description="客户提交拍摄预约后会显示在这里。" />
      : !bookings.length ? <EmptyState title="没有符合筛选的预约" action={{ label: '查看全部预约', onClick: () => changeFilter('all') }} />
      : <ul className="space-y-4">{bookings.map(booking => <li key={booking.id} className="space-y-2 rounded-[16px] bg-system-bg p-4 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="break-all font-medium">#{booking.id} · {booking.shoot_type}</h2><StatusBadge status={booking.status} /></div>
        <p className="text-body-sm text-label-muted">{dashboardBookingDate(booking.preferred_date)}{booking.location ? ` · ${booking.location}` : ''} · {booking.photographer_id ? `意向摄影师 #${booking.photographer_id}` : '未指定摄影师'}</p>
        {booking.note && <p className="break-words text-body-sm">{booking.note}</p>}
        <Link className="booking-row-link" to={withBusinessReturn(`/bookings/${booking.id}`, source)} onClick={() => rememberBusinessList(source)}>
          {hasBookingWriteAccess(business.data, booking) ? '核对并确认预约' : '查看预约详情'} <ConsoleIcon name="arrow" size={16} />
        </Link>
      </li>)}</ul>}
  </div></Layout>
}
