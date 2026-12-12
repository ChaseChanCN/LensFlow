import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, expect, it, vi } from 'vitest'
import { SaveRenditionButton } from './SaveRenditionButton'
import type { DraftSession, DraftState } from './DraftSession'
import { getRendition, listRenditions, saveRendition, type PhotoRendition } from '@/api/photoRenditions'
import { DEFAULT_EDITS } from '@/utils/imageEdit'
import { useAuthStore } from '@/stores/auth'
import { saveBlob } from '@/utils/download'
vi.mock('@/api/photoRenditions',async original=>({...await original<typeof import('@/api/photoRenditions')>(),getRendition:vi.fn(),listRenditions:vi.fn(),saveRendition:vi.fn()}))
vi.mock('@/utils/download',()=>({saveBlob:vi.fn()}))
const draft:DraftState={status:'saved',ready:true,parameters:DEFAULT_EDITS,revision:1,source_sha256:'a'.repeat(64),updated_at:null,dirty:false,historyEpoch:1}
const queued:PhotoRendition={id:4,order_id:7,photo_id:12,version_no:2,draft_revision:1,parameters:DEFAULT_EDITS,source_sha256:draft.source_sha256,state:'queued',sha256:null,size_bytes:null,width:null,height:null,mime:'image/jpeg',failure_code:null,created_at:'2026-10-27T00:00:00Z',updated_at:'2026-10-27T00:00:00Z'}
const ready:PhotoRendition={...queued,state:'ready',sha256:'b'.repeat(64),size_bytes:1234,width:517,height:606,updated_at:'2026-10-27T00:00:01Z'}
beforeEach(()=>{vi.resetAllMocks();useAuthStore.setState({user:{id:1,email:'p@test.com',name:'P',role:'photographer',created_at:''}});vi.mocked(listRenditions).mockResolvedValue([]);vi.mocked(saveRendition).mockResolvedValue(queued);vi.mocked(getRendition).mockResolvedValue(ready)})
function show(state=draft,ensure=vi.fn().mockResolvedValue(draft)){
  const client=new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0}}})
  const session={ensureSaved:ensure} as unknown as DraftSession
  const tree=(value:DraftState)=><QueryClientProvider client={client}><MemoryRouter><SaveRenditionButton orderId={7} photoId={12} draft={value} session={session} disabled={false}/></MemoryRouter></QueryClientProvider>
  const result=render(tree(state));return {...result,ensure,user:userEvent.setup(),update:(value:DraftState)=>result.rerender(tree(value))}
}
it('waits for acknowledged draft and actual persisted ready status, without downloading',async()=>{
  let acknowledge!:(value:DraftState)=>void,complete!:(value:PhotoRendition)=>void
  const ensure=vi.fn(()=>new Promise<DraftState>(r=>{acknowledge=r}))
  vi.mocked(getRendition).mockImplementation(()=>new Promise(r=>{complete=r}))
  const {user}=show(draft,ensure)
  await user.click(screen.getByRole('button',{name:'保存至交付库'}))
  expect(screen.getByText('正在保存草稿…')).toBeInTheDocument();expect(saveRendition).not.toHaveBeenCalled()
  acknowledge(draft)
  await waitFor(()=>expect(saveRendition).toHaveBeenCalledWith(7,12,expect.objectContaining({expected_revision:1,expected_source_sha256:draft.source_sha256}),expect.any(AbortSignal)))
  await waitFor(()=>expect(getRendition).toHaveBeenCalled())
  expect(screen.queryByText(/已保存至交付库/)).not.toBeInTheDocument()
  complete(ready)
  expect(await screen.findByText('已保存至交付库 · 版本 V2')).toBeInTheDocument()
  expect(screen.getByRole('button',{name:'保存至交付库'})).toBeDisabled()
  expect(saveBlob).not.toHaveBeenCalled()
})
it('does not keep an old rendered version marked current after new pixel changes',async()=>{
  vi.mocked(listRenditions).mockResolvedValue([ready])
  const {update}=show()
  await screen.findByText('已保存至交付库 · 版本 V2')
  update({...draft,dirty:true,status:'dirty',parameters:{...DEFAULT_EDITS,exposure_ev:1}})
  expect(screen.getByText('当前修改尚未保存')).toBeInTheDocument()
  expect(screen.getByRole('button',{name:'保存至交付库'})).toBeEnabled()
  expect(saveRendition).not.toHaveBeenCalled()
})
it('does not submit an artifact when draft CAS/save failed',async()=>{
  const ensure=vi.fn().mockRejectedValue(new Error('版本冲突，本地修改保留'))
  const {user}=show(draft,ensure)
  await user.click(screen.getByRole('button',{name:'保存至交付库'}))
  expect(await screen.findByRole('alert')).toHaveTextContent('版本冲突，本地修改保留')
  expect(saveRendition).not.toHaveBeenCalled();expect(saveBlob).not.toHaveBeenCalled()
})
it('keeps failed render visible and retryable rather than displaying success',async()=>{
  vi.mocked(getRendition).mockResolvedValue({...queued,state:'failed',failure_code:'STORAGE_UNAVAILABLE'})
  const {user}=show()
  await user.click(screen.getByRole('button',{name:'保存至交付库'}))
  expect(await screen.findByRole('alert')).toHaveTextContent('成品保存失败')
  expect(screen.getByRole('button',{name:'保存至交付库'})).toBeEnabled()
  expect(screen.queryByText(/已保存至交付库/)).not.toBeInTheDocument()
})
it('retries the same failed record and polls the new attempt rather than retaining the stale failure',async()=>{
  vi.mocked(getRendition).mockResolvedValue({...queued,state:'failed',failure_code:'IMAGE_BUSY'})
  const {user}=show()
  await user.click(screen.getByRole('button',{name:'保存至交付库'}))
  await screen.findByRole('alert')
  vi.mocked(getRendition).mockResolvedValue({...ready,updated_at:'2026-10-27T00:00:03Z'})
  vi.mocked(saveRendition).mockResolvedValue({...queued,updated_at:'2026-10-27T00:00:02Z'})
  await user.click(screen.getByRole('button',{name:'保存至交付库'}))
  expect(await screen.findByText('已保存至交付库 · 版本 V2')).toBeInTheDocument()
  expect(saveRendition).toHaveBeenCalledTimes(2)
})
