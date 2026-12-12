import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { DeliveryLibraryPage } from './DeliveryLibraryPage'
import { listRenditions, renditionContent, renditionThumbnail, retryRendition, type PhotoRendition } from '@/api/photoRenditions'
import { DEFAULT_EDITS } from '@/utils/imageEdit'
import { useAuthStore } from '@/stores/auth'
import { listOrders } from '@/api/orders'
import { loadCatalog } from '@/api/photoCatalog'
vi.mock('@/api/photoRenditions',async original=>({...await original<typeof import('@/api/photoRenditions')>(),listRenditions:vi.fn(),renditionContent:vi.fn(),renditionThumbnail:vi.fn(),retryRendition:vi.fn()}))
vi.mock('@/components/Layout',()=>({Layout:({children}:{children:React.ReactNode})=><>{children}</>}))
vi.mock('@/api/orders',()=>({listOrders:vi.fn()}))
vi.mock('@/api/photoCatalog',()=>({loadCatalog:vi.fn()}))
const ready:PhotoRendition={id:1,order_id:7,photo_id:12,version_no:1,draft_revision:3,parameters:DEFAULT_EDITS,source_sha256:'a'.repeat(64),state:'ready',sha256:'b'.repeat(64),size_bytes:1000,width:600,height:400,mime:'image/jpeg',failure_code:null,created_at:'2026-10-27T00:00:00Z',updated_at:'2026-10-27T00:00:01Z'}
const create=vi.fn(()=> 'blob:private-version'),revoke=vi.fn()
beforeEach(()=>{
  vi.resetAllMocks();vi.stubGlobal('URL',class extends URL{static createObjectURL=create;static revokeObjectURL=revoke})
  useAuthStore.setState({token:'test',isAuthenticated:true,user:{id:1,email:'p@test.com',name:'P',role:'photographer',created_at:''}})
  vi.mocked(listRenditions).mockResolvedValue([ready]);vi.mocked(renditionContent).mockResolvedValue(new Blob(['jpeg'],{type:'image/jpeg'}))
  vi.mocked(listOrders).mockResolvedValue([{id:7,status:'WAITING_DELIVERY',booking_id:1,client_id:2,photographer_id:1,created_at:'',updated_at:'',archived_at:null}])
  vi.mocked(renditionThumbnail).mockResolvedValue(new Blob(['thumbnail'],{type:'image/jpeg'}))
  vi.mocked(loadCatalog).mockResolvedValue({items:[],hasMore:false,nextCursor:null})
})
afterEach(()=>vi.unstubAllGlobals())
function show(path='/orders/7/delivery-library'){return render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0}}})}><MemoryRouter initialEntries={[path]}><Routes><Route path="/orders/:id/delivery-library" element={<DeliveryLibraryPage/>}/><Route path="/delivery-library" element={<DeliveryLibraryPage/>}/></Routes></MemoryRouter></QueryClientProvider>)}
it('never requests unpublished versions for a customer',()=>{
  useAuthStore.setState({user:{id:2,email:'c@test.com',name:'C',role:'client',created_at:''}});show()
  expect(screen.getByText('仅订单摄影师可访问交付库')).toBeInTheDocument()
  expect(listRenditions).not.toHaveBeenCalled();expect(renditionContent).not.toHaveBeenCalled()
})
it('uses authenticated private content and releases the object URL on closing preview',async()=>{
  show();const user=userEvent.setup()
  await user.click(await screen.findByRole('button',{name:'预览成品'}))
  expect(await screen.findByRole('img',{name:'照片 12 成品 V1'})).toHaveAttribute('src','blob:private-version')
  expect(renditionContent).toHaveBeenCalledWith(7,1,expect.any(AbortSignal))
  await user.click(screen.getByRole('button',{name:'关闭对话框'}))
  expect(revoke).toHaveBeenCalledWith('blob:private-version')
})
it('recovers the same historical version without changing draft parameters',async()=>{
  const failed={...ready,state:'failed' as const,failure_code:'STORAGE_UNAVAILABLE'}
  vi.mocked(listRenditions).mockResolvedValueOnce([failed]).mockResolvedValue([ready])
  vi.mocked(retryRendition).mockResolvedValue({...ready,state:'queued'})
  show();const user=userEvent.setup()
  await user.click(await screen.findByRole('button',{name:'重试 / 恢复此版本'}))
  expect(retryRendition).toHaveBeenCalledExactlyOnceWith(failed,expect.anything())
  expect(await screen.findByRole('button',{name:'预览成品'})).toBeInTheDocument()
})
it('lists real global records, scopes to the selected order and keeps navigation identities',async()=>{
  show('/delivery-library');const user=userEvent.setup()
  await screen.findByRole('button',{name:'预览成品'})
  expect(listRenditions).toHaveBeenCalledWith(undefined,expect.any(AbortSignal),undefined,undefined,undefined)
  expect(screen.getByRole('link',{name:'继续修图'})).toHaveAttribute('href','/orders/7/photos/12/edit?from=order')
  await user.selectOptions(screen.getByRole('combobox',{name:'订单'}),'7')
  await vi.waitFor(()=>expect(listRenditions).toHaveBeenCalledWith(7,expect.any(AbortSignal),undefined,undefined,undefined))
  expect(screen.getByRole('link',{name:'正式交付管理 →'})).toHaveAttribute('href','/orders/7/delivery?returnTo=%2Forders%2F7')
})
it('shows real thumbnails by default and loads full pixels only after opening preview',async()=>{
  show('/delivery-library')
  expect(await screen.findByRole('img',{name:'照片 12 成品 V1 缩略图'})).toBeInTheDocument()
  expect(renditionThumbnail).toHaveBeenCalledWith(7,1,512,expect.any(AbortSignal))
  expect(renditionContent).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button',{name:'列表'}))
  expect(screen.getByRole('button',{name:'列表'})).toHaveAttribute('aria-pressed','true')
  expect(renditionThumbnail).toHaveBeenCalledTimes(1)
})
it('uses server state filtering and distinguishes filtered empty from an empty library',async()=>{
  vi.mocked(listRenditions).mockImplementation(async(_order,_signal,_photo,_after,state)=>state==='failed'?[]:[ready])
  show('/delivery-library');await screen.findByRole('button',{name:'预览成品'})
  await userEvent.selectOptions(screen.getByRole('combobox',{name:'生成状态'}),'failed')
  expect(await screen.findByText('没有符合条件的成品')).toBeInTheDocument()
  expect(listRenditions).toHaveBeenLastCalledWith(undefined,expect.any(AbortSignal),undefined,undefined,'failed')
  expect(screen.queryByText('交付库暂无成品')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button',{name:'清除状态筛选'}))
  expect(await screen.findByRole('button',{name:'预览成品'})).toBeInTheDocument()
})
it('does not request private lists or thumbnails after the token is removed',()=>{
  useAuthStore.setState({token:null});show('/delivery-library')
  expect(listRenditions).not.toHaveBeenCalled();expect(renditionThumbnail).not.toHaveBeenCalled()
})
it('shows an accurate empty state without inventing saved versions',async()=>{
  vi.mocked(listRenditions).mockResolvedValue([])
  show('/delivery-library')
  expect(await screen.findByText('交付库暂无成品')).toBeInTheDocument()
  expect(screen.getByRole('button',{name:'选择订单开始修图'})).toBeInTheDocument()
  expect(screen.queryByRole('button',{name:'预览成品'})).not.toBeInTheDocument()
})
it('distinguishes a library read outage from an empty library and recovers on retry',async()=>{
  vi.mocked(listRenditions).mockRejectedValueOnce({isAxiosError:true,response:{status:503}}).mockResolvedValue([ready])
  show('/delivery-library')
  expect(await screen.findByRole('alert')).toHaveTextContent('成品库读取失败，请检查连接后重试')
  expect(screen.queryByText('交付库暂无成品')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button',{name:'重试'}))
  expect(await screen.findByRole('img',{name:'照片 12 成品 V1 缩略图'})).toBeInTheDocument()
})
