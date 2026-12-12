import { useEffect, useMemo, useRef, useState, type CSSProperties, type PointerEvent } from 'react'
import type { BrushMask, BrushPoint, BrushSettings, BrushStroke } from '@/utils/advancedImageEdits'
import { compositeBrushStroke, rasterizeBrush } from '@/utils/brushMask'
import type { BrushReference } from '@/utils/brushAutoMask'
import { pointerInImage } from '@/utils/imageGeometry'
import { LocalMaskOverlay } from './LocalMaskOverlay'

const clamp = (value: number) => Math.min(1, Math.max(0, value))
const quantize = (value: number) => Math.round(clamp(value) * 10000) / 10000
const CENTER = { x: 0.5, y: 0.5 }
const DIRECTION: Record<string, BrushPoint> = {
  ArrowLeft: { x: -1, y: 0 }, ArrowRight: { x: 1, y: 0 },
  ArrowUp: { x: 0, y: -1 }, ArrowDown: { x: 0, y: 1 },
}

export function BrushInteractionLayer({ mask, settings, geometry, budget, reference, commit }: {
  mask: BrushMask; settings: BrushSettings; geometry: readonly [number, number]; budget: number
  reference?: BrushReference
  commit: (stroke: BrushStroke) => void
}) {
  const [width, height] = geometry
  const layer = useRef<HTMLDivElement>(null)
  const cursor = useRef<HTMLSpanElement>(null)
  const keyboardPoint = useRef(CENTER)
  const gesture = useRef<{ pointer: number; stroke: BrushStroke } | null>(null)
  const frame = useRef(0)
  const [live, setLive] = useState<BrushStroke>()
  const committed = useMemo(() => rasterizeBrush(mask.strokes, width, height, reference),
    [mask.strokes, width, height, reference])
  const coverage = useMemo(() => {
    if (!live) return committed
    const current = { ...committed, values: committed.values.slice() }
    compositeBrushStroke(current, live, reference)
    return current
  }, [committed, live, reference])
  const { autoMask, tolerance, ...tipSettings } = settings
  const paint = settings.mode === 'paint'
  const auto_mask = paint && autoMask ? tolerance : null
  const enabled = budget > 0 && (paint || !!mask.strokes.length) && (auto_mask === null || !!reference)
  const strokeSettings = { ...tipSettings, density: paint ? settings.density : 100, auto_mask }
  const tip = live ?? settings

  useEffect(() => {
    layer.current?.focus({ preventScroll: true })
    return () => cancelAnimationFrame(frame.current)
  }, [])
  useEffect(() => {
    const cancel = () => {
      gesture.current = null
      cancelAnimationFrame(frame.current)
      frame.current = 0
      setLive(undefined)
    }
    window.addEventListener('blur', cancel)
    return () => window.removeEventListener('blur', cancel)
  }, [])

  const showTip = ({ x, y }: BrushPoint) => {
    if (!cursor.current) return
    cursor.current.style.left = `${x * 100}%`
    cursor.current.style.top = `${y * 100}%`
    cursor.current.hidden = false
  }
  const hideTip = () => { if (cursor.current) cursor.current.hidden = true }
  const pointOf = (event: PointerEvent<HTMLDivElement>): BrushPoint => {
    const { x, y } = pointerInImage(event.clientX, event.clientY, event.currentTarget.getBoundingClientRect())
    return { x: quantize(x), y: quantize(y) }
  }
  const append = (stroke: BrushStroke, point: BrushPoint) => {
    const last = stroke.points[stroke.points.length - 1]
    if (last.x === point.x && last.y === point.y) return
    // Thin long paths while retaining their start and most recent position.
    if (stroke.points.length >= budget && budget >= 8) {
      stroke.points = stroke.points.filter((_, index) => index % 2 === 0 || index === stroke.points.length - 1)
    }
    if (stroke.points.length < budget) stroke.points.push(point)
  }
  const requestOverlay = () => {
    if (frame.current) return
    frame.current = requestAnimationFrame(() => {
      frame.current = 0
      const stroke = gesture.current?.stroke
      if (stroke) setLive({ ...stroke, points: stroke.points.slice() })
    })
  }
  const finish = (event: PointerEvent<HTMLDivElement>, apply: boolean) => {
    const current = gesture.current
    if (current?.pointer !== event.pointerId) return
    cancelAnimationFrame(frame.current)
    frame.current = 0
    gesture.current = null
    setLive(undefined)
    if (apply) {
      append(current.stroke, pointOf(event))
      commit(current.stroke)
    }
    if (event.pointerType === 'touch') hideTip()
  }

  return <>
    <LocalMaskOverlay brush={coverage}/>
    <div ref={layer} className="photo-brush-surface" data-photo-brush data-brush-mode={settings.mode}
      role="button" tabIndex={0} aria-disabled={!enabled}
      aria-label="照片画笔，方向键移动笔尖，按回车落笔"
      style={{
        '--photo-brush-diameter': `${Math.min(width, height) * tip.size / 100}px`,
        '--photo-brush-feather': `${tip.feather / 2}%`,
      } as CSSProperties}
      onPointerDown={event => {
        if (event.altKey || event.button !== 0 || !event.isPrimary || !enabled || gesture.current) return
        const point = pointOf(event)
        gesture.current = { pointer: event.pointerId, stroke: { ...strokeSettings, points: [point] } }
        event.currentTarget.setPointerCapture(event.pointerId)
        event.currentTarget.focus({ preventScroll: true })
        showTip(point)
        requestOverlay()
      }}
      onPointerMove={event => {
        if (!event.isPrimary || event.altKey || !enabled) return
        const point = pointOf(event)
        showTip(point)
        if (gesture.current?.pointer === event.pointerId) {
          append(gesture.current.stroke, point)
          requestOverlay()
        }
      }}
      onPointerLeave={hideTip}
      onPointerUp={event => finish(event, true)}
      onPointerCancel={event => finish(event, false)}
      onLostPointerCapture={event => finish(event, false)}
      onBlur={hideTip}
      onKeyDown={event => {
        if (!enabled || gesture.current || event.altKey || event.ctrlKey || event.metaKey) return
        const delta = DIRECTION[event.key]
        if (delta) {
          event.preventDefault()
          const step = event.shiftKey ? 0.05 : 0.01
          keyboardPoint.current = { x: quantize(keyboardPoint.current.x + delta.x * step), y: quantize(keyboardPoint.current.y + delta.y * step) }
          showTip(keyboardPoint.current)
        } else if ((event.key === 'Enter' || event.key === ' ') && !event.repeat) {
          event.preventDefault()
          showTip(keyboardPoint.current)
          commit({ ...strokeSettings, points: [keyboardPoint.current] })
        }
      }}>
      <span className="photo-brush-tip" ref={cursor} hidden aria-hidden="true"/>
    </div>
  </>
}
