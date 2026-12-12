export interface ViewTransform { scale: number; translateX: number; translateY: number }
export interface ViewBounds { width: number; height: number; imageWidth: number; imageHeight: number }
export function fitScale(b: ViewBounds) { return Math.min(1, Math.max(1, b.width - 24) / b.imageWidth, Math.max(1, b.height - 24) / b.imageHeight) }
export function limitTransform(t: ViewTransform, b: ViewBounds): ViewTransform {
  const scale = Math.min(8, Math.max(Math.min(.25, fitScale(b) / 4), t.scale))
  const axis = (position: number, image: number, viewport: number) => image <= viewport - 24
    ? (viewport - image) / 2 : Math.min(12, Math.max(viewport - image - 12, position))
  return { scale, translateX: axis(t.translateX, b.imageWidth * scale, b.width), translateY: axis(t.translateY, b.imageHeight * scale, b.height) }
}
export function fitTransform(b: ViewBounds) { return limitTransform({ scale: fitScale(b), translateX: 0, translateY: 0 }, b) }
export function zoomAt(t: ViewTransform, scale: number, x: number, y: number, b: ViewBounds) {
  const clamped = limitTransform({ ...t, scale }, b).scale
  return limitTransform({ scale: clamped, translateX: x - (x - t.translateX) * clamped / t.scale,
    translateY: y - (y - t.translateY) * clamped / t.scale }, b)
}
export function wheelPixels(delta: number, mode: number, height: number) {
  return Math.max(-600, Math.min(600, delta * (mode === 1 ? 16 : mode === 2 ? height : 1)))
}

type Snapshot = ViewTransform & { dragging: boolean }
/** View-only camera. Frame-coalesced notifications never touch editing parameters. */
export class ViewportCamera {
  private bounds: ViewBounds = { width: 640, height: 480, imageWidth: 640, imageHeight: 480 }
  private identity: unknown
  private state: Snapshot = { ...fitTransform(this.bounds), dragging: false }
  private pending?: Snapshot
  private frame = 0
  private fitted = true
  private listeners = new Set<() => void>()
  subscribe = (listener: () => void) => { this.listeners.add(listener); return () => { this.listeners.delete(listener) } }
  snapshot = () => this.state
  private current() { return this.pending ?? this.state }
  private flush = () => { this.frame = 0; if (this.pending) { this.state = this.pending; this.pending = undefined; this.listeners.forEach(fn => fn()) } }
  private update(value: Partial<Snapshot>, immediate = false) {
    this.pending = { ...this.current(), ...value }
    if (immediate) { cancelAnimationFrame(this.frame); this.flush() }
    else if (!this.frame) this.frame = requestAnimationFrame(this.flush)
  }
  configure(bounds: ViewBounds, identity: unknown) {
    const reset = this.identity !== identity || bounds.imageWidth !== this.bounds.imageWidth || bounds.imageHeight !== this.bounds.imageHeight
    this.identity = identity
    this.bounds = bounds
    if (reset) this.fitted = true
    this.update(this.fitted ? { ...fitTransform(bounds), dragging: false } : limitTransform(this.current(), bounds), true)
  }
  zoom(scale: number, x = this.bounds.width / 2, y = this.bounds.height / 2) {
    if (!Number.isFinite(scale) || scale <= 0) return
    this.fitted = false
    this.update(zoomAt(this.current(), scale, x, y, this.bounds))
  }
  wheel(delta: number, mode: number, x: number, y: number) {
    this.zoom(this.current().scale * Math.exp(-wheelPixels(delta, mode, this.bounds.height) * .0015), x, y)
  }
  pan(x: number, y: number) { this.fitted = false; const t = this.current(); this.update(limitTransform({ ...t, translateX: t.translateX + x, translateY: t.translateY + y }, this.bounds)) }
  pinch(ratio: number, x: number, y: number) { this.zoom(this.current().scale * ratio, x, y) }
  drag(active: boolean) { this.update({ dragging: active }, true) }
  fit = () => { this.fitted = true; this.update({ ...fitTransform(this.bounds), dragging: false }, true) }
  minimum = () => Math.min(.25, fitScale(this.bounds) / 4)
  dispose = () => { cancelAnimationFrame(this.frame); this.frame = 0; this.pending = undefined }
}
