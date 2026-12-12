import { useEffect, type ReactNode } from 'react'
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
import { DashboardOrderTask } from '@/components/workspace/DashboardOrderTask'
import { useWorkspaceMedia } from '@/components/workspace/useWorkspaceMedia'
import { WorkActivity } from '@/components/workspace/WorkActivity'
import { useDashboardPosition } from '@/components/workspace/useDashboardPosition'
import { ConsoleIcon } from '@/components/workspace/ConsoleIcon'
import { RecentRenditionSummary } from '@/components/workspace/RecentRenditionSummary'
import './dashboard-blueprint.css'

export function DashboardPage() {
  const user = useAuthStore(state => state.user)
  const business = useBusinessSession()
  const media = useWorkspaceMedia()
  const scope = dashboardScope(business.data, user?.id)
  const allowed = !!scope && scope.role !== 'legacy' && !business.isPending && !business.isError
  const admin = allowed && scope.role === 'company_admin'
  const staff = scope?.role === 'staff'
  const photoWork = hasPhotographerCapability(business.data)
  const bookings = useQuery({ queryKey: ['bookings', user?.id, 'dashboard', scope?.key], queryFn: listBookings, enabled: allowed, retry: false })
  const orders = useQuery({ queryKey: ['orders', user?.id, 'dashboard', scope?.key], queryFn: listOrders, enabled: allowed, retry: false })
  const members = useQuery({ queryKey: ['company-members', scope?.companyId], queryFn: listMembers, enabled: admin, retry: false })
  const directory = useQuery({ queryKey: ['company-photographers', scope?.companyId], queryFn: ({ signal }) => listPhotographers(scope!.companyId!, signal), enabled: admin, retry: false })
  useDashboardPosition(allowed ? scope.key : undefined, orders.isSuccess && bookings.isSuccess)
  const permissionError = [bookings.error, orders.error, members.error].find(error => isAxiosError(error) && error.response?.status === 403)
  const refreshBusiness = business.refetch
  useEffect(() => { if (permissionError) void refreshBusiness() }, [permissionError, refreshBusiness])

  if (business.isPending) return <Layout><LoadingState label="正在核验工作区" /></Layout>
  if (business.isError || permissionError) return <Layout><p className="p-4 text-label-muted">原有任务已暂停显示，请重新核验当前公司与成员身份。</p><ErrorState title="暂时无法确认当前工作权限" onRetry={() => { void business.refetch() }} /></Layout>
  if (!allowed) return <Layout><EmptyState title="请先查看公司与成员状态" description="企业审核与成员激活完成后，工作任务会显示在这里。" action={{ label: '查看申请状态', onClick: () => { window.location.assign('/company/status') } }} /></Layout>

  const pending = pendingDashboardBookings(bookings.data ?? [], scope)
  const tasks = classifyDashboardOrders(orders.data ?? [], scope)
  const continuing = tasks.waiting.filter(task => ['CONFIRMED', 'WAITING_SHOOT', 'PENDING_CONFIRM'].includes(task.order.status))
  const immediate = tasks.action
  const waiting = tasks.waiting.filter(task => !continuing.includes(task))
  const companyTasks = classifyDashboardOrders((orders.data ?? []).filter(order => order.company_id === scope.companyId), scope)
  const historicalTasks = [...tasks.action, ...tasks.waiting].filter(task => task.source === 'legacy')
  const companyPending = pending.filter(booking => booking.company_id === scope.companyId)
  const pendingMembers = members.data?.filter(member => member.status === 'pending') ?? []
  const blockedAssignment = bookings.isSuccess && pending.length > 0 && directory.isSuccess && directory.data.length === 0
  const memberPath = withBusinessReturn('/company/members', '/dashboard')
  const firstUse = orders.isSuccess && bookings.isSuccess && !orders.data.length && !bookings.data.length
  return <Layout><div className="dashboard-blueprint">
    <WorkspaceHeader title="工作台" description="让每一次拍摄都有清晰的下一步。"
      actions={`${business.data?.company?.name} · ${staff ? '员工 · 只读' : admin ? '公司管理员' : '摄影师'}`} />
    <div className="dashboard-first-screen"><section className="dashboard-panel dashboard-priority" aria-label={staff ? '公司订单进度' : '继续工作'} data-cursor-card>
      <div className="dashboard-section-head"><div><span className="material-overline">{staff ? 'WORKSPACE / OVERVIEW' : 'UP NEXT'}</span><h2>{staff ? '公司业务进度' : '继续工作'}</h2></div><Link to="/orders?stage=active">{staff ? '查看订单' : '查看进行中订单'} <ConsoleIcon name="arrow" size={16} /></Link></div>
      <section aria-label="待确认预约">
        {bookings.isPending ? <LoadingState label="正在加载预约" /> : bookings.isError ? <ErrorState title="预约加载失败" onRetry={() => { void bookings.refetch() }} /> : pending.length > 0 ? <ul className="dashboard-task-list">{pending.slice(0, 3).map(booking => <li key={booking.id} className="dashboard-task" data-cursor-card><div className="dashboard-task-symbol"><ConsoleIcon name="calendar" /></div><div className="dashboard-task-copy"><h3>预约 #{booking.id} · {booking.shoot_type}<span>待确认{booking.company_id === null ? ' · 本人历史' : ''}</span></h3><p>{dashboardBookingDate(booking.preferred_date)}{booking.location ? ` · ${booking.location}` : ''}{booking.photographer_id ? '' : ' · 待分配摄影师'}</p></div><Link className="workspace-action-link" to={withBusinessReturn(`/bookings/${booking.id}`, '/dashboard')}>{staff ? '查看预约' : '处理预约'} →</Link></li>)}</ul> : <p className="dashboard-quiet">暂无待确认预约。</p>}
        {bookings.isSuccess && pending.length > 3 && <p className="dashboard-footnote">显示最近收到的3项，其余请进入预约管理。</p>}
      </section>
      {orders.isPending ? <LoadingState label="正在加载订单" /> : orders.isError ? <ErrorState title="订单任务加载失败" onRetry={() => { void orders.refetch() }} /> : <section aria-label={staff ? '只读订单动态' : '需你推进的订单'}><ul className="dashboard-task-list">{(staff ? [...tasks.waiting] : immediate).slice(0, 4).map(task => <DashboardOrderTask key={task.order.id} task={task} media={media} editable={!staff} />)}</ul>
        {!(staff ? tasks.waiting : immediate).length && <p className="dashboard-quiet">{staff ? '当前没有进行中的公司订单。' : '当前没有需要立即处理的订单。'}</p>}
        {(staff ? tasks.waiting : immediate).length > 4 && <p className="dashboard-footnote">首页显示4项，其余请进入订单管理。</p>}</section>}
      {firstUse && <div className="dashboard-first-use"><h3>{admin ? '先完成接单准备' : '当前还没有业务记录'}</h3><p>{admin ? '核对团队成员和接拍资格，客户预约后即可开始安排工作。' : staff ? '收到业务后，公司动态会显示在这里。' : '分配给你的订单和可处理预约会显示在这里。'}</p><Link to={admin ? memberPath : '/orders'}>{admin ? '检查成员与预约资格' : '查看订单'} →</Link></div>}
    </section><aside className="dashboard-side">
      <section className="dashboard-panel dashboard-overview" aria-label="当前业务概况"><div className="dashboard-section-head"><h2>当前业务概况</h2><span className="dashboard-scope">{staff || admin ? '当前公司订单' : '当前公司 · 本人负责订单'}</span></div><dl>
        {bookings.isSuccess && <div><dt>待确认预约</dt><dd>{companyPending.length}</dd></div>}
        {orders.isSuccess && <><div><dt>{staff ? '进行中订单' : '可继续推进'}</dt><dd>{staff ? companyTasks.waiting.length : companyTasks.action.length + companyTasks.waiting.filter(task => ['CONFIRMED', 'WAITING_SHOOT', 'PENDING_CONFIRM'].includes(task.order.status)).length}</dd></div><div><dt>等待客户操作</dt><dd>{companyTasks.waiting.filter(task => ['WAITING_SELECTION', 'WAITING_CLIENT_CONFIRM'].includes(task.order.status)).length}</dd></div></>}
        {admin && members.isSuccess && <div><dt>待审核成员</dt><dd>{pendingMembers.length}</dd></div>}
      </dl>{orders.isSuccess && historicalTasks.length > 0 && <div className="dashboard-history-scope"><strong>本人历史 · 未关联公司</strong><p>{historicalTasks.length} 个进行中订单，已在任务中单独标注；不计入上方公司概况。</p></div>}<p className="dashboard-footnote">仅统计本次已读取的授权记录。{staff ? '当前身份仅可查看。' : ''}</p><Link to="/orders">查看订单 <ConsoleIcon name="arrow" size={15} /></Link></section>
    {admin && <section className="dashboard-panel dashboard-notices" aria-label="公司管理员提醒">
      {blockedAssignment && <p>待确认预约暂时无人可分配。客户仍可提交预约，请先开放管理员或摄影师的预约资格。<Link to={memberPath}>设置成员与预约资格 →</Link></p>}
      {members.isSuccess && pendingMembers.length > 0 && <p>已加载成员中有 {pendingMembers.length} 位等待加入审核。<Link to={memberPath}>查看加入申请 →</Link></p>}
      {members.isSuccess && members.data.length === 500 && <p>当前只载入前500位成员，不代表全部成员总数。</p>}
      {members.isError && <ErrorState title="成员申请信息读取失败" onRetry={() => { void members.refetch() }} />}
      {directory.isError && pending.length > 0 && <ErrorState title="暂无法核验可分配摄影师" onRetry={() => { void directory.refetch() }} />}
    </section>}
    {!staff && orders.isSuccess && (waiting.length > 0 || continuing.length > 0) && <section className="dashboard-panel dashboard-waiting" aria-label="等待与安排"><h2>等待与安排</h2><ul>{[...continuing, ...waiting].slice(0, 3).map(task => <li key={task.order.id}><div><span>订单 #{task.order.id}</span><small>{task.stage}{task.source === 'legacy' ? ' · 本人历史' : ''}</small></div><Link to={orderBusinessPath(task.order.id, `/orders/${task.order.id}`, '/dashboard')}>查看进度 →</Link></li>)}</ul><p className="dashboard-footnote">拍摄安排与客户等待事项，独立于立即待办。</p></section>}
    </aside></div>
    <section className="dashboard-resources" aria-label="业务资源"><div className="dashboard-section-head"><div><span className="material-overline">YOUR WORKSPACE</span><h2>业务资源</h2></div><span>从需求到成片，找到每一环工作。</span></div><div className="dashboard-resource-grid">
      <Resource icon="orders" title="订单与项目" description="拍摄、选片与交付，按阶段有序推进。" to="/orders" action="打开订单" secondary={{ to: '/orders?stage=active', label: '进行中项目' }} featured />
      <Resource icon="calendar" title="预约与客户需求" description="核对拍摄需求，安排摄影师与拍摄时间。" to="/bookings" action={staff ? '查看预约' : '管理预约'} />
      <Resource icon="image" title="影像与交付" description={photoWork ? '从订单进入图库与修图，集中管理保存的成品。' : '进入订单，查看授权照片与业务进度。'} to={photoWork ? '/delivery-library' : '/orders'} action={photoWork ? '打开成品库' : '查看订单照片'} secondary={photoWork ? { to: '/orders', label: '选择订单与照片' } : undefined}>
        {!staff && <RecentRenditionSummary compact />}
      </Resource>
      <Resource icon="team" title="团队与工作室" description={admin ? '成员协作、摄影师与接拍资格。' : '查看当前工作室与自己的成员身份。'} to={admin ? memberPath : '/company/status'} action={admin ? '管理团队' : '查看工作室'} secondary={admin ? { to: '/company/status', label: '公司状态' } : undefined} />
    </div></section>
    {orders.isSuccess ? <WorkActivity orders={orders.data} scope={scope} onForbidden={refreshBusiness} /> : <section className="dashboard-panel"><h2>工作轨迹</h2><p className="dashboard-quiet">{orders.isError ? '订单未读取成功，暂不统计活动。' : '正在核对活动范围。'}</p></section>}
  </div></Layout>
}

function Resource({ icon, title, description, to, action, secondary, featured, children }: { icon: 'orders' | 'calendar' | 'image' | 'team'; title: string; description: string; to: string; action: string; secondary?: { to: string; label: string }; featured?: boolean; children?: ReactNode }) {
  return <article className={'dashboard-resource' + (featured ? ' is-featured' : '')} data-cursor-card>
    <span className="dashboard-resource-icon"><ConsoleIcon name={icon} size={21} /></span>
    <div className="dashboard-resource-body"><h3>{title}</h3><p>{description}</p>
      <div className="dashboard-resource-links"><Link to={to}>{action}<ConsoleIcon name="arrow" size={15} /></Link>{secondary && <Link className="is-secondary" to={secondary.to}>{secondary.label}</Link>}</div>
      {children}
    </div>
  </article>
}
