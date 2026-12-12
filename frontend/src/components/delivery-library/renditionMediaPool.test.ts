import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { renditionThumbnail } from '@/api/photoRenditions'
import { RenditionMediaPool } from './renditionMediaPool'
vi.mock('@/api/photoRenditions',()=>({renditionThumbnail:vi.fn()}))
const create=vi.fn(()=>`blob:${Math.random()}`),revoke=vi.fn()
beforeEach(()=>{vi.resetAllMocks();vi.stubGlobal('URL',class extends URL{static createObjectURL=create;static revokeObjectURL=revoke})})
afterEach(()=>vi.unstubAllGlobals())
it.each([10,50,100])('bounds %s visible rendition requests to two and releases every created URL',async count=>{
  const complete:Array<()=>void>=[]
  vi.mocked(renditionThumbnail).mockImplementation(()=>new Promise(resolve=>complete.push(()=>resolve(new Blob(['jpeg'],{type:'image/jpeg'})))))
  const pool=new RenditionMediaPool(true)
  const detach=Array.from({length:count},(_,i)=>pool.subscribe({id:i+1,order_id:i%2+7},vi.fn()))
  expect(renditionThumbnail).toHaveBeenCalledTimes(2)
  complete[0]();await vi.waitFor(()=>expect(renditionThumbnail).toHaveBeenCalledTimes(3))
  expect(renditionThumbnail).toHaveBeenNthCalledWith(1,7,1,512,expect.any(AbortSignal))
  expect(renditionThumbnail).toHaveBeenNthCalledWith(2,8,2,512,expect.any(AbortSignal))
  detach.forEach(fn=>fn());pool.dispose()
  complete.slice(1).forEach(fn=>fn());await Promise.resolve();await Promise.resolve()
  expect(renditionThumbnail).toHaveBeenCalledTimes(3)
  expect(revoke).toHaveBeenCalledTimes(create.mock.calls.length)
  expect(pool.images.snapshot(1,512).url).toBeUndefined()
})
it('blocks requests in an unauthenticated scope and ignores late completions after disposal',async()=>{
  const unauthenticated=new RenditionMediaPool(false)
  const off=unauthenticated.subscribe({id:1,order_id:7},vi.fn())
  expect(renditionThumbnail).not.toHaveBeenCalled();off();unauthenticated.dispose()
  let finish!:(blob:Blob)=>void
  vi.mocked(renditionThumbnail).mockImplementation(()=>new Promise(resolve=>{finish=resolve}))
  const pool=new RenditionMediaPool(true);pool.subscribe({id:1,order_id:7},vi.fn())
  const signal=vi.mocked(renditionThumbnail).mock.calls[0][3]
  pool.dispose();expect(signal.aborted).toBe(true);finish(new Blob(['late']));await Promise.resolve()
  expect(create).not.toHaveBeenCalled()
})
