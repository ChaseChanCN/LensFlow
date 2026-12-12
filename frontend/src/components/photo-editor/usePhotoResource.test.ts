import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { AxiosError } from 'axios'
import { loadPhotoPreview } from '@/api/imageEdit'
import { decodePhoto } from './imageResource'
import { usePhotoResource } from './usePhotoResource'
vi.mock('@/api/imageEdit',async original=>({...await original<typeof import('@/api/imageEdit')>(),loadPhotoPreview:vi.fn(),getPreviewSourceHash:()=> 'a'.repeat(64),getPreviewSourceSize:()=>undefined}))
vi.mock('./imageResource',()=>({decodePhoto:vi.fn()}))
const blob=new Blob(['jpeg'],{type:'image/jpeg'})
const resource=()=>({width:800,height:600,image:{} as ImageBitmap,dispose:vi.fn()})
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(r=>{resolve=r});return {promise,resolve}}
const tick=async()=>{for(let n=0;n<8;n++)await Promise.resolve()}
beforeEach(()=>{vi.resetAllMocks();vi.useFakeTimers();vi.mocked(loadPhotoPreview).mockResolvedValue(blob);vi.mocked(decodePhoto).mockResolvedValue(resource())})
afterEach(()=>{vi.useRealTimers()})
it('aborts an old photo load and never decodes its late response into the current photo',async()=>{
  const first=deferred<Blob>();vi.mocked(loadPhotoPreview).mockReturnValueOnce(first.promise)
  const view=renderHook(({id})=>usePhotoResource(id),{initialProps:{id:1}})
  const signal=vi.mocked(loadPhotoPreview).mock.calls[0][1]
  view.rerender({id:2});await act(tick)
  expect(signal.aborted).toBe(true)
  const current=view.result.current.resource
  await act(async()=>{first.resolve(blob);await tick()})
  expect(view.result.current.photoId).toBe(2)
  expect(view.result.current.resource).toBe(current)
  expect(decodePhoto).toHaveBeenCalledTimes(1)
})
it('disposes a late decoded bitmap after a photo switch, and the current bitmap on unmount',async()=>{
  const decoding=deferred<ReturnType<typeof resource>>(),old=resource(),next=resource()
  vi.mocked(decodePhoto).mockReturnValueOnce(decoding.promise).mockResolvedValue(next)
  const view=renderHook(({id})=>usePhotoResource(id),{initialProps:{id:1}})
  await act(tick);view.rerender({id:2});await act(tick)
  await act(async()=>{decoding.resolve(old);await tick()})
  expect(old.dispose).toHaveBeenCalledOnce();expect(view.result.current.resource).toBe(next)
  view.unmount();expect(next.dispose).toHaveBeenCalledOnce()
})
it('caps busy GET retries and cancels their pending delay on switching photos',async()=>{
  const busy=Object.assign(new AxiosError('busy'),{response:{status:429}})
  vi.mocked(loadPhotoPreview).mockRejectedValue(busy)
  const view=renderHook(()=>usePhotoResource(1))
  await act(tick);await act(async()=>{await vi.advanceTimersByTimeAsync(2000)})
  expect(loadPhotoPreview).toHaveBeenCalledTimes(4)
  expect(view.result.current.error).toContain('服务忙')
  view.unmount()
  vi.mocked(loadPhotoPreview).mockClear()
  const second=renderHook(({id})=>usePhotoResource(id),{initialProps:{id:1}})
  await act(tick);vi.mocked(loadPhotoPreview).mockResolvedValue(blob)
  second.rerender({id:2});await act(tick)
  await act(async()=>{await vi.advanceTimersByTimeAsync(2000)})
  expect(loadPhotoPreview).toHaveBeenCalledTimes(2)
  expect(second.result.current.photoId).toBe(2)
})
it('does not fetch or retain a private resource before metadata permission succeeds',async()=>{
  const view=renderHook(({enabled})=>usePhotoResource(1,enabled),{initialProps:{enabled:false}})
  await act(tick);expect(loadPhotoPreview).not.toHaveBeenCalled()
  view.rerender({enabled:true});await act(tick)
  expect(view.result.current.resource).toBeDefined()
  view.rerender({enabled:false});expect(view.result.current.resource).toBeUndefined()
})
