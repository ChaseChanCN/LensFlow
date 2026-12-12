import { type ReactNode, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useAuthStore } from '@/stores/auth'
import { MaterialScope } from '@/components/material/MaterialScope'
import { ThemeToggle } from '@/components/material/ThemeToggle'
import { BrandMark } from '@/components/material/BrandMark'
import { logout } from '@/api/auth'
import { useToastStore } from '@/stores/toast'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { hasPhotographerCapability, hasCompanyAccess } from '@/api/business'
import { DropdownMenu } from '@/components/controls'
import { Modal } from '@/components/ui/Modal'
import { mountModal } from '@/components/ui/modalManager'
import { useMaterialTheme } from '@/components/material/MaterialTheme'
import { ConsoleDock } from './workspace/ConsoleDock'
import { ConsoleIcon } from './workspace/ConsoleIcon'
import './workspace.css'
import './business/business-navigation.css'
import './workspace/pro-workspace.css'
import './controls/controls.css'
import './workspace/console-navigation.css'

interface LayoutProps {
  children: ReactNode
  title?: string
  appearance?: 'default' | 'material'
}

export function Layout({ children, title = 'LensFlow', appearance = 'material' }: LayoutProps) {
  const location = useLocation()
  const navigate = useNavigate()
  const user = useAuthStore((s) => s.user)
  const business = useBusinessSession()
  const [loggingOut, setLoggingOut] = useState(false)
  const [drawer, setDrawer] = useState(false)
  const [tool, setTool] = useState<'文档' | '费用' | '工单' | '消息通知' | '账户与偏好' | null>(null)

  const handleLogout = async () => {
    if (loggingOut) return
    setLoggingOut(true)
    const token = useAuthStore.getState().token
    try {
      await logout()
    } catch {
      useToastStore.getState().addToast({ type: 'warning', message: '已退出本机；服务器撤销未确认，请勿将仍有效的登录凭据交给他人。', duration: 8000 })
    } finally {
      // Never clear a newer account while an old logout request is completing.
      if (useAuthStore.getState().token === token) {
        useAuthStore.getState().logout()
        navigate('/login')
      }
      setLoggingOut(false)
    }
  }

  const verified = !business.isPending && !business.isError && business.data?.user?.id === user?.id
  const active = verified && user?.role === 'photographer' && hasCompanyAccess(business.data)
  const legacy = verified && business.data?.legacy_access_available
  const role = active ? business.data?.membership?.role : undefined
  const labels = { company_admin: '公司管理员', photographer: '摄影师', staff: '员工 · 只读' }
  const home = user?.role === 'admin' ? '/platform/companies' : active ? '/dashboard' : '/company/status'
  const homeLabel = user?.role === 'admin' ? '平台工作区' : active ? '工作台' : '申请状态'
  const businesses = [
    ...(active ? [{ to: '/bookings', label: '预约管理' }] : []),
    ...(active || legacy ? [{ to: '/orders', label: active ? '订单管理' : '本人历史订单' }] : []),
    ...(role === 'company_admin' ? [{ to: '/company/storefront', label: '门店管理' }] : []),
    ...(active && hasPhotographerCapability(business.data) ? [{ to: '/delivery-library', label: '成品库' }] : []),
  ]
  const organization = [
    ...(role === 'company_admin' ? [{ to: '/company/members', label: '成员与摄影师' }] : []),
    { to: '/company/status', label: active ? '公司概况与状态' : '申请与成员状态' },
  ]
  const identity = user?.role === 'admin' ? '平台管理工作区' : role ? `${business.data?.company?.name} · ${labels[role]}` : '公司申请与访问状态'
  const navLink = (item: { to: string; label: string }) => {
    const path = location.pathname
    const current = item.to === '/orders' ? path === '/orders' || path.startsWith('/orders/')
      : item.to === '/bookings' ? path === '/bookings' || path.startsWith('/bookings/') : path === item.to
    return <Link key={item.to} to={item.to} aria-current={current ? 'page' : undefined} className="workspace-nav-link"
      onClick={() => setDrawer(false)}>{item.label}</Link>
  }

  const content = (
    <div className={`workspace-shell flex min-h-screen flex-col bg-system-bg-grouped ${appearance === 'material' ? 'material-layout' : ''}`}>
      <a className="workspace-skip-link" href="#workspace-main">跳到主要内容</a>
      <ConsoleDock>
          <button type="button" className="console-menu-button" aria-label="打开工作区导航" aria-expanded={drawer} aria-haspopup="dialog" onClick={() => setDrawer(true)}><ConsoleIcon name="menu" /></button>
          <Link to={home} className="console-brand" aria-label={`${title} · ${homeLabel}`}><BrandMark compact />{title}</Link>
          <Link className="console-home" to={home} aria-current={location.pathname === home ? 'page' : undefined}>{homeLabel}</Link>
          <div className="console-topbar-space" />
          <div className="console-tools" aria-label="工作区工具">
            {(['文档', '费用', '工单'] as const).map(name => <button type="button" className="console-tool" key={name} aria-haspopup="dialog" aria-expanded={tool === name} onClick={() => setTool(name)}>{name}</button>)}
            <button type="button" className="console-notification" aria-label="消息通知" aria-haspopup="dialog" aria-expanded={tool === '消息通知'} onClick={() => setTool('消息通知')}><ConsoleIcon name="bell" /></button>
            <DropdownMenu aria-label="用户菜单" items={[{ label: '账户与偏好', onClick: () => setTool('账户与偏好') }, { label: '账户安全', onClick: () => navigate('/account/security') }, { label: user?.role === 'admin' ? '平台审核工作区' : '企业与成员状态', onClick: () => navigate(user?.role === 'admin' ? '/platform/companies' : '/company/status') }, 'separator', { label: loggingOut ? '正在退出' : '退出', disabled: loggingOut, onClick: () => { void handleLogout() } }]}><span className="console-user"><span className="console-avatar"><ConsoleIcon name="user" size={17} /></span><span>{user?.name || '当前账户'}</span></span></DropdownMenu>
          </div>
      </ConsoleDock>
      {drawer && <WorkspaceDrawer onClose={() => setDrawer(false)}><p className="console-drawer-identity">{identity}</p><nav aria-label="工作区资源">
        {user?.role === 'admin' ? <section><h3>平台管理</h3>{navLink({ to: '/platform/companies', label: '公司审核' })}</section> : user?.role === 'photographer' && <>
          {active && <section><h3>概览</h3>{navLink({ to: '/dashboard', label: '工作台' })}</section>}
          {businesses.length > 0 && <section><h3>业务管理</h3>{businesses.map(navLink)}</section>}
          <section><h3>组织管理</h3>{organization.map(navLink)}</section>
        </>}
      </nav><div className="console-drawer-tools">{(['文档', '费用', '工单'] as const).map(name => <button type="button" key={name} aria-haspopup="dialog" onClick={() => { setDrawer(false); setTool(name) }}>{name}</button>)}</div></WorkspaceDrawer>}
      <Modal isOpen={tool !== null} onClose={() => setTool(null)} title={tool ?? ''} size="sm">
        <div className="console-tool-content">{tool === '文档' ? <><p>工作区使用指引</p><ol><li>从预约详情核对需求与拍摄安排。</li><li>在订单中上传照片、进入修图与整理选片。</li><li>成品保存至交付库后，另行确认正式交付。</li></ol><p>企业成员权限与本人历史订单分别核验。</p></>
          : tool === '账户与偏好' ? <><strong>{user?.name || '当前账户'}</strong><p>{identity}</p><div className="console-theme-row"><span>工作区主题</span><ThemeToggle /></div></>
          : tool === '消息通知' ? <><p>工作区消息中心尚未开通。</p><p>请在预约、订单详情和企业状态页查看实际业务进度。</p></>
          : <><p>{tool}功能尚未开通。</p><p>当前工作区未提供{tool === '费用' ? '账户余额、账单或在线付费' : '工单提交与跟踪'}服务。</p></>}</div>
      </Modal>
      <main id="workspace-main" tabIndex={-1} className={`mx-auto w-full max-w-5xl flex-1 py-2 pro-workspace-main${location.pathname === '/company/status' ? ' is-onboarding' : ''}`}>
        {children}
      </main>
    </div>
  )
  return appearance === 'material' ? <MaterialScope>{content}</MaterialScope> : content
}

function WorkspaceDrawer({ children, onClose }: { children: ReactNode; onClose: () => void }) {
  const { theme } = useMaterialTheme()
  const root = useRef<HTMLDivElement>(null), panel = useRef<HTMLElement>(null)
  const close = useRef(onClose)
  useEffect(() => { close.current = onClose }, [onClose])
  useEffect(() => {
    if (!root.current || !panel.current) return
    return mountModal({ root: root.current, panel: panel.current, depth: 0, options: () => ({ closeOnEsc: true, onClose: () => close.current() }) })
  }, [])
  return createPortal(<div ref={root} className="lf-material material-portal console-drawer-backdrop" data-theme={theme} data-modal-root="" onClick={event => { if (event.currentTarget === event.target) onClose() }}>
    <aside ref={panel} className="console-drawer" role="dialog" aria-modal="true" aria-label="工作区导航" tabIndex={-1}>
      <header><h2>工作区导航</h2><button type="button" aria-label="关闭工作区导航" onClick={onClose}><ConsoleIcon name="close" /></button></header>
      {children}
    </aside></div>, document.body)
}
