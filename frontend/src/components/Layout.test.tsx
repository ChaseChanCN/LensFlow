import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, expect, it, vi } from 'vitest'
import { useAuthStore } from '@/stores/auth'
import { Layout } from './Layout'
import { logout } from '@/api/auth'
import { useToastStore } from '@/stores/toast'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import type { BusinessSession, MemberRole } from '@/api/business'

vi.mock('@/components/business/useBusinessSession', () => ({ useBusinessSession: vi.fn() }))
vi.mock('@/api/auth', () => ({ logout: vi.fn() }))
vi.mock('@/components/material/ThemeToggle', () => ({ ThemeToggle: () => <button>主题</button> }))
const user = { id: 7, role: 'photographer' as const, name: '团队成员', email: null, created_at: '' }
function session(role: MemberRole = 'photographer'): BusinessSession {
  return { user, company: { id: 3, name: '光影工作室', description: null, contact_phone: null, status: 'approved', founder_user_id: 7, reviewed_at: null, reviewed_by: null, review_reason: null, created_at: '', updated_at: '' },
    membership: { id: 4, user_id: 7, company_id: 3, name: user.name, role, status: 'active', is_photographer: role === 'photographer', is_bookable: false, created_at: '', approved_at: null }, legacy_access_available: false }
}
function business(data: BusinessSession = session(), extras = {}) {
  vi.mocked(useBusinessSession).mockReturnValue({ data, isPending: false, isError: false, ...extras } as unknown as ReturnType<typeof useBusinessSession>)
}
function show(path = '/dashboard') {
  return render(<MemoryRouter initialEntries={[path]}><Routes><Route path="*" element={<Layout>内容</Layout>} /><Route path="/login" element={<h1>登录页</h1>} /><Route path="/account/security" element={<h1>账户安全目标</h1>} /></Routes></MemoryRouter>)
}
const link = (name: string) => screen.queryByRole('link', { name, hidden: true })
beforeEach(() => { vi.clearAllMocks(); useAuthStore.getState().setSession(user, 'test-session'); useToastStore.setState({ toasts: [] }); business() })


async function openDrawer() { await userEvent.click(screen.getByRole('button', { name: '打开工作区导航' })); return screen.getByRole('dialog', { name: '工作区导航' }) }
it('renders compact topbar and actual administrator destinations', async () => {
  business(session('company_admin')); show()
  expect(link('工作台')).toHaveAttribute('href', '/dashboard')
  const drawer = await openDrawer()
  expect(within(drawer).getByText('光影工作室 · 公司管理员')).toBeInTheDocument()
  for (const [name, href] of [['预约管理','/bookings'], ['订单管理','/orders'], ['成员与摄影师','/company/members']]) expect(within(drawer).getByRole('link', { name })).toHaveAttribute('href', href)
  expect(within(drawer).getByRole('link', { name: '工作台' })).toHaveAttribute('aria-current', 'page')
  expect(link('成品库')).not.toBeInTheDocument()
  expect(link('公司审核')).not.toBeInTheDocument()
})
it('traps keyboard focus and restores it after Escape', async () => {
  show(); const trigger=screen.getByRole('button',{name:'打开工作区导航'}); const drawer=await openDrawer()
  const close=within(drawer).getByRole('button',{name:'关闭工作区导航'}); close.focus(); await userEvent.keyboard('{Shift>}{Tab}{/Shift}')
  expect(drawer.contains(document.activeElement)).toBe(true)
  await userEvent.keyboard('{Escape}'); expect(screen.queryByRole('dialog')).not.toBeInTheDocument(); expect(trigger).toHaveFocus()
})
it('opens real account security independently of company capability', async () => {
  business({user,company:null,membership:null,legacy_access_available:false});show()
  await userEvent.click(screen.getByRole('button',{name:'用户菜单'}))
  await userEvent.click(screen.getByRole('menuitem',{name:'账户安全'}))
  expect(screen.getByRole('heading',{name:'账户安全目标'})).toBeInTheDocument()
})
it('retains manager navigation while adding image resources only for a dual-role administrator',async()=>{
  const data=session('company_admin');business({...data,membership:{...data.membership!,is_photographer:true}});show();await openDrawer()
  expect(link('成员与摄影师')).toBeInTheDocument();expect(link('成品库')).toBeInTheDocument()
})
it('closes on backdrop and on navigation', async () => {
  show(); let drawer=await openDrawer(); await userEvent.click(drawer.parentElement!); expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  drawer=await openDrawer(); await userEvent.click(within(drawer).getByRole('link',{name:'订单管理'})); expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})
it.each(['photographer','staff'] as const)('keeps %s out of member approval',async role=>{
  business(session(role)); show(); const drawer=await openDrawer(); expect(within(drawer).getByRole('link',{name:'订单管理'})).toBeInTheDocument()
  expect(link('成员与摄影师')).not.toBeInTheDocument(); expect(link('成品库')!==null).toBe(role==='photographer')
})
it.each(['/orders/7','/orders/7/photos/11/edit','/orders/7/delivery'])('highlights order context %s',async path=>{show(path); await openDrawer(); expect(link('订单管理')).toHaveAttribute('aria-current','page'); expect(link('成品库')).not.toHaveAttribute('aria-current')})
it.each(['pending','rejected','disabled'] as const)('retains onboarding for %s',async status=>{
  const data=session();business({...data,membership:{...data.membership!,status}});show('/company/status');await openDrawer()
  expect(link('申请与成员状态')).toHaveAttribute('aria-current','page');expect(link('订单管理')).not.toBeInTheDocument();expect(link('工作台')).not.toBeInTheDocument()
})
it('limits legacy access to explicit history',async()=>{business({user,company:null,membership:null,legacy_access_available:true});show('/orders');await openDrawer();expect(link('本人历史订单')).toHaveAttribute('href','/orders');expect(link('成品库')).not.toBeInTheDocument()})
it('withdraws stale roles after identity failure',async()=>{business(session('company_admin'),{isError:true});show();await openDrawer();expect(link('订单管理')).not.toBeInTheDocument();expect(link('成员与摄影师')).not.toBeInTheDocument()})
it('keeps platform navigation independent',async()=>{const platform={...user,role:'admin' as const};useAuthStore.getState().setSession(platform,'platform');business({user:platform,company:null,membership:null,legacy_access_available:false});show('/platform/companies');await openDrawer();expect(link('公司审核')).toHaveAttribute('aria-current','page');expect(link('订单管理')).not.toBeInTheDocument()})
it.each(['费用','工单','消息通知'])('discloses unavailable %s without fictional counts',async name=>{show();await userEvent.click(screen.getByRole('button',{name}));expect(screen.getByRole('dialog')).toHaveTextContent('尚未开通');expect(document.querySelector('a[href="#"]')).toBeNull()})
it.each([false,true])('revokes logout and clears local state on failure=%s',async failure=>{
  if(failure)vi.mocked(logout).mockRejectedValue(new Error('offline'));else vi.mocked(logout).mockResolvedValue()
  show();await userEvent.click(screen.getByRole('button',{name:'用户菜单'}));await userEvent.click(screen.getByRole('menuitem',{name:'退出'}));expect(await screen.findByRole('heading',{name:'登录页'})).toBeInTheDocument();expect(logout).toHaveBeenCalledOnce();expect(useAuthStore.getState().token).toBeNull()
  if(failure)expect(useToastStore.getState().toasts.some(row=>row.message.includes('服务器撤销未确认'))).toBe(true)
})
