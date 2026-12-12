import { useLayoutEffect, useRef, useState, useSyncExternalStore } from 'react'
import { ViewportCamera } from './viewportTransform'

export function useViewportCamera(width: number, height: number, identity: unknown, cropping: boolean) {
  const stage = useRef<HTMLDivElement>(null)
  const [camera] = useState(() => new ViewportCamera())
  const transform = useSyncExternalStore(camera.subscribe, camera.snapshot, camera.snapshot)
  useLayoutEffect(() => {
    const node = stage.current
    if (!node) return
    const configure = () => camera.configure({ width: Math.max(1, node.clientWidth), height: Math.max(1, node.clientHeight), imageWidth: width, imageHeight: height }, identity)
    configure()
    const observer = new ResizeObserver(configure)
    observer.observe(node)
    return () => observer.disconnect()
  }, [camera, width, height, identity])
  useLayoutEffect(() => {
    const node = stage.current
    if (!node) return
    const points = new Map<number, { x: number; y: number }>()
    const end = () => { const ids = [...points.keys()]; points.clear(); ids.forEach(id => { if (node.hasPointerCapture(id)) node.releasePointerCapture(id) }); camera.drag(false) }
    const position = (event: PointerEvent | WheelEvent) => { const rect = node.getBoundingClientRect(); return { x: event.clientX - rect.left, y: event.clientY - rect.top } }
    const wheel = (event: WheelEvent) => {
      event.preventDefault()
      if (event.buttons) return
      const p = position(event); camera.wheel(event.deltaY, event.deltaMode, p.x, p.y)
    }
    const down = (event: PointerEvent) => {
      if (cropping || (event.pointerType !== 'touch' && event.button !== 0)
        || (event.target instanceof Element && event.target.closest('button,a,input,select'))) return
      if (!event.altKey && event.target instanceof Element && event.target.closest('[data-photo-brush]')) return
      event.preventDefault(); points.set(event.pointerId, position(event)); node.setPointerCapture(event.pointerId); camera.drag(true)
    }
    const move = (event: PointerEvent) => {
      const previous = points.get(event.pointerId)
      if (!previous) return
      if (event.pointerType !== 'touch' && event.buttons === 0) { end(); return }
      event.preventDefault()
      const p = position(event), other = [...points.entries()].find(([id]) => id !== event.pointerId)?.[1]
      if (other && points.size === 2) {
        const before = Math.hypot(previous.x - other.x, previous.y - other.y)
        const after = Math.hypot(p.x - other.x, p.y - other.y)
        if (before > 0 && after > 0) camera.pinch(after / before, (previous.x + other.x) / 2, (previous.y + other.y) / 2)
        camera.pan((p.x - previous.x) / 2, (p.y - previous.y) / 2)
      } else if (points.size === 1) camera.pan(p.x - previous.x, p.y - previous.y)
      points.set(event.pointerId, p)
    }
    const up = (event: PointerEvent) => { points.delete(event.pointerId); if (node.hasPointerCapture(event.pointerId)) node.releasePointerCapture(event.pointerId); camera.drag(points.size > 0) }
    const lost = (event: PointerEvent) => { points.delete(event.pointerId); camera.drag(points.size > 0) }
    node.addEventListener('wheel', wheel, { passive: false })
    node.addEventListener('pointerdown', down)
    node.addEventListener('pointermove', move)
    node.addEventListener('pointerup', up)
    node.addEventListener('pointercancel', up)
    node.addEventListener('lostpointercapture', lost)
    window.addEventListener('blur', end)
    return () => {
      end(); camera.dispose()
      node.removeEventListener('wheel', wheel); node.removeEventListener('pointerdown', down)
      node.removeEventListener('pointermove', move); node.removeEventListener('pointerup', up)
      node.removeEventListener('pointercancel', up); node.removeEventListener('lostpointercapture', lost)
      window.removeEventListener('blur', end)
    }
  }, [camera, identity, cropping])
  return { stage, camera, transform }
}
