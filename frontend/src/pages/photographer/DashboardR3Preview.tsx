import { useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { isAxiosError } from 'axios'
import { Layout } from '@/components/Layout'
import { listBookings } from '@/api/bookings'
import { listOrders } from '@/api/orders'
import { hasPhotographerCapability, listMembers, listPhotographers } from '@/api/business'
import { useAuthStore } from '@/stores/auth'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { dashboardScope, classifyDashboardOrders, pendingDashboardBookings, dashboardBookingDate } from '@/utils/dashboardTasks'
import { orderBusinessPath, withBusinessReturn } from '@/utils/businessNavigation'
import { WorkspaceHeader } from '@/components/workspace/WorkspaceHeader'
import { useWorkspaceMedia } from '@/components/workspace/useWorkspaceMedia'
import { WorkActivity } from '@/components/workspace/WorkActivity'
import { useDashboardPosition } from '@/components/workspace/useDashboardPosition'
import { ConsoleIcon } from '@/components/workspace/ConsoleIcon'
import { RecentRenditionSummary } from '@/components/workspace/RecentRenditionSummary'
import './dashboard-r3.css'
import { R3FeaturedProject } from '@/components/workspace/R3FeaturedProject'
import { useR3Project } from '@/components/workspace/useR3Project'
import { DashboardOrderTask } from '@/components/workspace/DashboardOrderTask'

export function DashboardR3Preview({ preview = true }: { preview?: boolean }) {
  const dashboardPath = preview ? '/dev/dashboard-r3' : '/dashboard'
  const user = useAuthStore(state => state.user)
  const business = useBusinessSession()
  const media = useWorkspaceMedia()
  const scope = dashboardScope(business.data, user?.id)
  const allowed = !!scope && scope.role !== 'legacy' && !business.isPending && !business.isError
  const admin = allowed && scope.role === 'company_admin'
  const staff = scope?.role === 'staff'
  const photographer = scope?.role === 'photographer'
  const photoWork = hasPhotographerCapability(business.data)
  const bookings = useQuery({ queryKey: ['bookings', user?.id, 'dashboard', scope?.key], queryFn: listBookings, enabled: allowed, retry: false })
  const orders = useQuery({ queryKey: ['orders', user?.id, 'dashboard', scope?.key], queryFn: listOrders, enabled: allowed, retry: false })
  const members = useQuery({ queryKey: ['company-members', scope?.companyId], queryFn: listMembers, enabled: admin, retry: false })
  const directory = useQuery({ queryKey: ['company-photographers', scope?.companyId], queryFn: ({ signal }) => listPhotographers(scope!.companyId!, signal), enabled: admin, retry: false })
  useDashboardPosition(allowed ? scope.key + ':r3:' + dashboardPath : undefined, orders.isSuccess && bookings.isSuccess)
  const project = useR3Project(orders.data ?? [], allowed ? scope : null, business.data, media, business.refetch)
  const permissionError = [bookings.error, orders.error, members.error].find(error => isAxiosError(error) && error.response?.status === 403)
  const refreshBusiness = business.refetch
  useEffect(() => { if (permissionError) void refreshBusiness() }, [permissionError, refreshBusiness])

  if (business.isPending) return <Layout><LoadingState label="正在核验工作区" /></Layout>
  if (business.isError || permissionError) return <Layout><p className="p-4 text-label-muted">原有任务已暂停显示，请重新核验当前公司与成员身份。</p><ErrorState title="暂时无法确认当前工作权限" onRetry={() => { void business.refetch() }} /></Layout>
  if (!allowed) return <Layout><EmptyState title="请先查看公司与成员状态" description="企业审核与成员激活完成后，工作任务会显示在这里。" action={{ label: '查看申请状态', onClick: () => { window.location.assign('/company/status') } }} /></Layout>

  const pending = pendingDashboardBookings(bookings.data ?? [], scope)
  const historicalBookings = pending.filter(booking => booking.company_id === null)
  const tasks = classifyDashboardOrders(orders.data ?? [], scope)
  const continuing = tasks.waiting.filter(task => task.source === 'company' && ['CONFIRMED', 'WAITING_SHOOT', 'PENDING_CONFIRM'].includes(task.order.status))
  const companyImmediate = tasks.action.filter(task => task.source === 'company' && task.order.id !== project.value?.task.order.id)
  const companyWaiting = tasks.waiting.filter(task => task.source === 'company')
  const waiting = companyWaiting.filter(task => !continuing.includes(task))
  const companyTasks = classifyDashboardOrders((orders.data ?? []).filter(order => order.company_id === scope.companyId), scope)
  const historicalTasks = [...tasks.action, ...tasks.waiting].filter(task => task.source === 'legacy')
  const companyPending = pending.filter(booking => booking.company_id === scope.companyId)
  const pendingMembers = members.data?.filter(member => member.status === 'pending') ?? []
  const blockedAssignment = bookings.isSuccess && companyPending.length > 0 && directory.isSuccess && directory.data.length === 0
  const memberPath = withBusinessReturn('/company/members', dashboardPath)
  const hasCompanyHistory = (orders.data ?? []).some(order => order.company_id === scope.companyId)
    || (bookings.data ?? []).some(booking => booking.company_id === scope.companyId)
  const firstUse = orders.isSuccess && bookings.isSuccess && !hasCompanyHistory
  const orderRows = staff ? [...companyTasks.action, ...companyTasks.waiting] : companyImmediate
  const hasNotices = admin && (blockedAssignment || pendingMembers.length > 0 || members.isError || (directory.isError && companyPending.length > 0) || members.data?.length === 500)
  return <Layout><div className="dashboard-r3 dashboard-blueprint">
    {preview && <div className="r3-preview-bar"><span>本地构图预览 · R3.1</span><Link to="/dev/dashboard-r2">对照 R2 本地回退版本 <ConsoleIcon name="arrow" size={14} /></Link></div>}
    <WorkspaceHeader title="工作台" description={business.data?.company?.name}
      actions={<span className="r3-role">{staff ? '员工 · 只读' : admin ? '公司管理员' : '摄影师'}</span>} />
    <section className="r3-overview" aria-label="当前业务概况">
      <div className="r3-overview-heading"><h2>业务概况</h2><p>{staff || admin ? '本公司 · 已读取记录' : '本人负责的公司业务 · 已读取记录'}</p></div>
      <dl>
        <div><dt>待确认预约</dt><dd>{bookings.isSuccess ? companyPending.length : '—'}</dd></div>
        <div><dt>{staff ? '进行中订单' : '可继续推进'}</dt><dd>{orders.isSuccess ? (staff ? orderRows.length : companyTasks.action.length + continuing.length) : '—'}</dd></div>
        <div><dt>等待客户操作</dt><dd>{orders.isSuccess ? companyWaiting.filter(task => ['WAITING_SELECTION', 'WAITING_CLIENT_CONFIRM'].includes(task.order.status)).length : '—'}</dd></div>
        {admin && <div><dt>待审核成员</dt><dd>{members.isSuccess ? pendingMembers.length : '—'}</dd></div>}
      </dl>
    </section>
    {hasNotices && <section className="r3-notices" aria-label="公司管理员提醒">
      {blockedAssignment && <p><span>待确认预约暂无可分配的摄影师</span><Link to={memberPath}>设置预约资格 <ConsoleIcon name="arrow" size={16} /></Link></p>}
      {pendingMembers.length > 0 && <p><span>{pendingMembers.length} 位成员待审核</span><Link to={memberPath}>查看加入申请 <ConsoleIcon name="arrow" size={16} /></Link></p>}
      {members.data?.length === 500 && <p>已载入前 500 位成员</p>}
      {members.isError && <ErrorState title="成员申请信息读取失败" onRetry={() => { void members.refetch() }} />}
      {directory.isError && companyPending.length > 0 && <ErrorState title="暂无法核验可分配摄影师" onRetry={() => { void directory.refetch() }} />}
    </section>}
    <div className={'r3-work-area' + (project.value ? ' has-project' : '')} data-role={scope.role}>
      {project.value && photographer && <R3FeaturedProject project={project.value} media={media} returnTo={dashboardPath} />}
      <section className="dashboard-panel r3-tasks" aria-label={staff ? '公司订单进度' : '待处理事项'}>
        <div className="dashboard-section-head">
          <h2>{staff ? '业务进度' : '待处理事项'}</h2>
          <Link to={withBusinessReturn('/orders?stage=active', dashboardPath)}>进行中订单 <ConsoleIcon name="arrow" size={16} /></Link>
        </div>
        <section aria-label="待确认预约">
          {bookings.isPending ? <LoadingState label="正在加载预约" /> : bookings.isError ? <ErrorState title="预约加载失败" onRetry={() => { void bookings.refetch() }} />
            : companyPending.length > 0 ? <ul className="r3-task-list">{companyPending.slice(0, 2).map(booking =>
              <BookingTask key={booking.id} booking={booking} returnTo={dashboardPath} action={staff ? '查看预约' : '处理预约'} />)}</ul>
            : !firstUse && <p className="r3-empty-line">暂无待确认预约</p>}
          {companyPending.length > 2 && <Link className="r3-more" to={withBusinessReturn('/bookings?status=pending', dashboardPath)}>查看全部待确认预约 <ConsoleIcon name="arrow" size={16} /></Link>}
        </section>
        {orders.isPending ? <LoadingState label="正在加载订单" /> : orders.isError ? <ErrorState title="订单任务加载失败" onRetry={() => { void orders.refetch() }} />
          : <section aria-label={staff ? '只读订单动态' : '需你推进的订单'}>
            {orderRows.length > 0 ? <ul className="r3-task-list">{orderRows.slice(0, 3).map(task =>
              <DashboardOrderTask key={task.order.id} task={task} media={media} editable={!staff && photoWork} returnTo={dashboardPath} />)}</ul>
              : !firstUse && <p className="r3-empty-line">{staff ? '暂无进行中的公司订单' : '暂无其他待办订单'}</p>}
            {orderRows.length > 3 && <Link className="r3-more" to={withBusinessReturn('/orders?stage=active', dashboardPath)}>查看全部进行中订单 <ConsoleIcon name="arrow" size={16} /></Link>}
          </section>}
        {project.loading && <p className="r3-empty-line" role="status">正在查找可编辑的照片…</p>}
        {project.failed && <p className="r3-empty-line" role="alert">部分照片信息未加载。<button type="button" onClick={project.retry}>重试照片信息</button></p>}
        {firstUse && <div className="r3-first-use"><p>暂无公司预约或订单</p>{admin && <Link className="r3-more" to={memberPath}>检查成员与预约资格 <ConsoleIcon name="arrow" size={16} /></Link>}</div>}
      </section>
      {project.value && admin && <R3FeaturedProject project={project.value} media={media} returnTo={dashboardPath} />}
    </div>
    <section className="r3-resources" aria-labelledby="dashboard-resources-title">
      <div className="dashboard-section-head"><h2 id="dashboard-resources-title">业务入口</h2></div>
      <div className="r3-directory">
        <Resource returnTo={dashboardPath} icon="calendar" title={staff ? '预约列表' : '预约管理'} description={staff ? '查看拍摄需求' : '确认需求与分配摄影师'} to="/bookings" />
        <Resource returnTo={dashboardPath} icon="orders" title="订单管理" description="查看拍摄、选片与交付进度" to="/orders" />
        {admin && <Resource returnTo={dashboardPath} icon="store" title="门店管理" description="发布项目、分类与样片" to="/company/storefront" />}
        <Resource returnTo={dashboardPath} icon="image" title={photoWork ? '成品库' : '项目影像'} description={photoWork ? '查看已保存的成品' : '在授权订单中查看影像'} to={photoWork ? '/delivery-library' : '/orders?stage=active'} />
        <Resource returnTo={dashboardPath} icon="team" title={admin ? '成员管理' : '工作室状态'} description={admin ? '审核成员与设置预约资格' : '查看公司与成员状态'} to={admin ? '/company/members' : '/company/status'} />
      </div>
      {photoWork && <RecentRenditionSummary compact />}
    </section>
    {!staff && orders.isSuccess && (waiting.length > 0 || continuing.length > 0) && <section className="r3-waiting" aria-label="等待与安排">
      <div className="dashboard-section-head"><h2>拍摄安排与客户待办</h2></div>
      <ul>{[...continuing, ...waiting].slice(0, 4).map(task => <li key={task.order.id}>
        <Link to={orderBusinessPath(task.order.id, '/orders/' + task.order.id, dashboardPath)}>
          <span>订单 #{task.order.id}<small>{task.stage}</small></span><ConsoleIcon name="arrow" size={16} />
        </Link>
      </li>)}</ul>
    </section>}
    {(historicalTasks.length > 0 || historicalBookings.length > 0) && <section className="dashboard-panel r3-history" aria-label="本人历史业务">
      <div className="dashboard-section-head"><h2>本人历史业务</h2><span>未关联公司</span></div>
      {historicalBookings.length > 0 && <ul className="r3-task-list">{historicalBookings.slice(0, 2).map(booking =>
        <BookingTask key={booking.id} booking={booking} action="查看预约" returnTo={dashboardPath} />)}</ul>}
      {historicalTasks.length > 0 && <ul className="r3-task-list">{historicalTasks.slice(0, 4).map(task =>
        <DashboardOrderTask key={task.order.id} task={task} media={media} editable={!staff} returnTo={dashboardPath} />)}</ul>}
      {historicalTasks.length > 4 && <Link className="r3-more" to={withBusinessReturn('/orders?stage=active', dashboardPath)}>查看本人历史订单 <ConsoleIcon name="arrow" size={16} /></Link>}
    </section>}
    {orders.isSuccess ? <WorkActivity orders={orders.data} scope={scope} onForbidden={refreshBusiness} compactExplanation />
      : <section className="dashboard-panel"><h2>工作轨迹</h2><p className="dashboard-quiet">{orders.isError ? '订单未加载，暂无法统计活动。' : '正在加载订单活动…'}</p></section>}
  </div></Layout>
}

function BookingTask({ booking, action, returnTo }: { booking: Awaited<ReturnType<typeof listBookings>>[number]; action: string; returnTo: string }) {
  return <li className="r3-task-row">
    <span className="r3-row-icon"><ConsoleIcon name="calendar" size={18} /></span>
    <div><h3>预约 #{booking.id} · {booking.shoot_type}</h3>
      <p>{dashboardBookingDate(booking.preferred_date)} · 待确认{booking.photographer_id ? '' : ' · 待分配'}</p></div>
    <Link to={withBusinessReturn('/bookings/' + booking.id, returnTo)}>{action} <ConsoleIcon name="arrow" size={16} /></Link>
  </li>
}

function Resource({ icon, title, description, to, returnTo }: { icon: 'orders' | 'calendar' | 'image' | 'store' | 'team'; title: string; description: string; to: string; returnTo: string }) {
  return <Link to={withBusinessReturn(to, returnTo)} aria-label={title} aria-description={description}>
    <span className="r3-resource-icons"><ConsoleIcon name={icon} size={20} /><ConsoleIcon name="arrow" size={16} /></span>
    <span><strong>{title}</strong><small>{description}</small></span>
  </Link>
}
