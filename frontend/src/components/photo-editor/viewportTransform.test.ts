import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { fitTransform, limitTransform, ViewportCamera, wheelPixels, zoomAt } from './viewportTransform'
const bounds={width:800,height:600,imageWidth:1600,imageHeight:1200}
beforeEach(() => { vi.useFakeTimers(); vi.stubGlobal('requestAnimationFrame',(fn:FrameRequestCallback)=>setTimeout(()=>fn(0),16)); vi.stubGlobal('cancelAnimationFrame',clearTimeout) })
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })
it('preserves the mouse image-coordinate invariant for continuous anchored scaling',()=>{
  const before={scale:1,translateX:-400,translateY:-300}
  for(const scale of [1.001,1.237,2.345,7.999]){
    const next=zoomAt(before,scale,320,250,bounds)
    expect((320-next.translateX)/next.scale).toBeCloseTo((320-before.translateX)/before.scale,8)
    expect((250-next.translateY)/next.scale).toBeCloseTo((250-before.translateY)/before.scale,8)
  }
})
it('normalizes wheel pixel, line and page units and bounds pathological deltas',()=>{
  expect(wheelPixels(32,0,600)).toBe(wheelPixels(2,1,600))
  expect(wheelPixels(120,0,600)).toBe(wheelPixels(.2,2,600))
  expect(wheelPixels(100000,0,600)).toBe(600)
})
it('centers small images and keeps every enlarged image edge reachable without losing the image',()=>{
  const fit=fitTransform(bounds)
  expect(fit.scale).toBeCloseTo(.48)
  const huge=limitTransform({scale:2,translateX:10000,translateY:-10000},bounds)
  expect(huge.translateX).toBe(12);expect(huge.translateY).toBe(600-2400-12)
  const small=limitTransform({scale:.2,translateX:10000,translateY:10000},bounds)
  expect(small.translateX).toBe((800-320)/2)
})
it('coalesces wheel frames, permits fractional zoom and resets only photo/geometry state',async()=>{
  const camera=new ViewportCamera(),listener=vi.fn()
  camera.configure(bounds,1);camera.subscribe(listener)
  const before=camera.snapshot().scale
  camera.wheel(-3,0,400,300);camera.wheel(-3,0,400,300);camera.wheel(-3,0,400,300)
  expect(listener).not.toHaveBeenCalled()
  await vi.advanceTimersByTimeAsync(17)
  expect(listener).toHaveBeenCalledTimes(1)
  expect(camera.snapshot().scale).toBeCloseTo(before*Math.exp(.0135))
  camera.zoom(1);await vi.advanceTimersByTimeAsync(17)
  expect(camera.snapshot().scale).toBe(1)
  camera.configure({...bounds,width:900},1);expect(camera.snapshot().scale).toBe(1)
  camera.configure(bounds,2);expect(camera.snapshot().scale).toBe(before)
  camera.dispose()
})
it('stops dragging on release and never leaks scheduled frames after disposal',async()=>{
  const camera=new ViewportCamera();camera.configure(bounds,1)
  camera.drag(true);expect(camera.snapshot().dragging).toBe(true)
  camera.pan(10,10);camera.drag(false);expect(camera.snapshot().dragging).toBe(false)
  const listener=vi.fn();camera.subscribe(listener);camera.zoom(2);camera.dispose()
  await vi.advanceTimersByTimeAsync(100);expect(listener).not.toHaveBeenCalled()
})
