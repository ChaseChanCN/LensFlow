import { render,screen } from '@testing-library/react'
import { QueryClient,QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach,expect,it,vi } from 'vitest'
import { listRenditions,type PhotoRendition } from '@/api/photoRenditions'
import { useAuthStore } from '@/stores/auth'
import { RecentRenditionSummary } from './RecentRenditionSummary'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import type { BusinessSession } from '@/api/business'
vi.mock('@/api/photoRenditions',()=>({listRenditions:vi.fn()}))
vi.mock('@/components/business/useBusinessSession',()=>({useBusinessSession:vi.fn()}))
const session: BusinessSession = { user:{id:3,name:'P',email:'p@test.com',role:'photographer',created_at:''},
  company:{id:1,name:'公司',description:null,contact_phone:null,status:'approved',founder_user_id:3,reviewed_at:null,reviewed_by:null,review_reason:null,created_at:'',updated_at:''},
  membership:{id:3,user_id:3,company_id:1,name:'P',role:'photographer',status:'active',is_bookable:false,created_at:'',approved_at:null},legacy_access_available:true }
beforeEach(()=>{vi.resetAllMocks();useAuthStore.setState({user:session.user,token:'test'});vi.mocked(useBusinessSession).mockReturnValue({data:session,isPending:false,isError:false} as unknown as ReturnType<typeof useBusinessSession>)})
function show(compact=false){render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0}}})}><MemoryRouter><RecentRenditionSummary compact={compact}/></MemoryRouter></QueryClientProvider>)}
it('uses real ready metadata and offers the correct order collection without claiming delivery',async()=>{
  vi.mocked(listRenditions).mockResolvedValue([{id:10,order_id:37,photo_id:11,version_no:2,updated_at:'2026-10-30T08:00:00Z'} as PhotoRendition]);show()
  expect(await screen.findByText('照片 #11 · V2')).toBeInTheDocument()
  expect(screen.getByRole('link',{name:'查看成品 →'})).toHaveAttribute('href','/orders/37/delivery-library?state=ready')
  expect(listRenditions).toHaveBeenCalledWith(undefined,expect.any(AbortSignal),undefined,undefined,'ready')
  expect(screen.queryByText('已正式交付')).not.toBeInTheDocument()
})
it('does not invent a version when no rendition is saved',async()=>{
  vi.mocked(listRenditions).mockResolvedValue([]);show();expect(await screen.findByText('尚未保存成品，修图完成后可保存至交付库。')).toBeInTheDocument()
  expect(screen.queryByRole('link')).not.toBeInTheDocument()
})
it('keeps failures distinct from empty state',async()=>{
  vi.mocked(listRenditions).mockRejectedValue(Error('network'));show();expect(await screen.findByRole('alert')).toHaveTextContent('成品信息暂不可用')
  expect(screen.getByRole('button',{name:'重试成品信息'})).toBeInTheDocument()
})
it('does not request private metadata without a token',()=>{
  useAuthStore.setState({token:null});show();expect(listRenditions).not.toHaveBeenCalled()
})
it('does not request or link write-only renditions for a staff member',()=>{
  vi.mocked(useBusinessSession).mockReturnValue({data:{...session,membership:{...session.membership!,role:'staff'}},isPending:false,isError:false} as unknown as ReturnType<typeof useBusinessSession>)
  show();expect(listRenditions).not.toHaveBeenCalled();expect(screen.queryByRole('region')).not.toBeInTheDocument()
})
it('does not use a legacy flag to expose the global rendition module',()=>{
  vi.mocked(useBusinessSession).mockReturnValue({data:{...session,company:null,membership:null},isPending:false,isError:false} as unknown as ReturnType<typeof useBusinessSession>)
  show();expect(listRenditions).not.toHaveBeenCalled();expect(screen.queryByRole('link')).not.toBeInTheDocument()
})

it('integrates a successful empty rendition read without an isolated heading',async()=>{
  vi.mocked(listRenditions).mockResolvedValue([]);show(true)
  expect(await screen.findByText('尚无已保存成品 · 从订单选择照片开始修图。')).toBeInTheDocument()
  expect(screen.queryByRole('heading',{name:'最近成品'})).not.toBeInTheDocument()
  expect(screen.queryByRole('link')).not.toBeInTheDocument()
})
