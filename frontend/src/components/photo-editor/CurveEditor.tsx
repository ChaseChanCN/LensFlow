import { useEffect, useId, useMemo, useRef, useState, type PointerEvent } from 'react'
import { Button } from '@/components/ui'
import type { CurveChannel } from '@/utils/advancedImageEdits'
import type { CurveHistogram } from '@/utils/advancedImagePixels'
import {
  CURVE_MIN_DISTANCE, CURVE_POINT_LIMIT, curvePoints, makeToneCurve,
  type Curve, type CurvePoint, type FreeCurve,
} from '@/utils/toneCurve'
import { AdjustmentSlider } from './AdjustmentSlider'
import type { EditHistoryControls } from './useEditHistory'

const WIDTH = 280
const HEIGHT = 186
const INSET = 10
const COLORS = { rgb: '#f4f6ff', red: '#ff8a84', green: '#9addaa', blue: '#9ec4ff' }
const HIST_COLORS = { rgb: '#788191', red: '#763f49', green: '#3d6859', blue: '#3c5784' }
const plotX = (value: number) => INSET + value * (WIDTH - 2 * INSET)
const plotY = (value: number) => HEIGHT - INSET - value * (HEIGHT - 2 * INSET)
const normalized = (number: number) => Math.round(Math.max(0, Math.min(1, number)) * 10000) / 10000

function movePoint(points: readonly CurvePoint[], index: number, point: CurvePoint): FreeCurve {
  const next = [...points]
  const x = index === 0 || index === points.length - 1 ? points[index].x
    : Math.max(points[index - 1].x + CURVE_MIN_DISTANCE, Math.min(points[index + 1].x - CURVE_MIN_DISTANCE, point.x))
  next[index] = { x, y: point.y }
  return { points: next }
}

export function CurveEditor({ curve, channel, histogram, history, onChange, onReset }: {
  curve?: Curve; channel: CurveChannel; histogram?: CurveHistogram
  history: EditHistoryControls; onChange: (curve: FreeCurve, control?: string) => void; onReset: () => void
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const gesture = useRef<{ pointerId: number; index: number; points: readonly CurvePoint[] } | null>(null)
  const [selection, setSelection] = useState(0)
  const pointId = useId()
  const points = useMemo(() => curvePoints(curve), [curve])
  const map = useMemo(() => makeToneCurve(curve), [curve])
  const selected = Math.min(selection, points.length - 1)
  const point = points[selected]
  const canRemove = selected > 0 && selected < points.length - 1
  const control = 'curve-' + channel
  const bins = histogram?.[channel]

  useEffect(() => {
    const element = canvas.current
    const section = element?.closest('details')
    if (!element || !section) return
    const draw = () => {
      if (!section.open) return
      const context = element.getContext('2d')
      if (!context?.canvas) return
      context.clearRect(0, 0, WIDTH, HEIGHT)
      if (bins) {
        const max = Math.max(1, ...bins)
        context.fillStyle = HIST_COLORS[channel]
        context.beginPath()
        context.moveTo(plotX(0), plotY(0))
        bins.forEach((value, index) => context.lineTo(plotX(index / (bins.length - 1)), plotY(0.88 * Math.sqrt(value / max))))
        context.lineTo(plotX(1), plotY(0))
        context.closePath()
        context.fill()
      }
      context.strokeStyle = '#555d6b'
      context.lineWidth = 1
      context.beginPath()
      for (let i = 0; i <= 4; i++) {
        const value = i / 4
        context.moveTo(plotX(value), plotY(0)); context.lineTo(plotX(value), plotY(1))
        context.moveTo(plotX(0), plotY(value)); context.lineTo(plotX(1), plotY(value))
      }
      context.stroke()
      context.setLineDash([4, 3])
      context.beginPath()
      context.moveTo(plotX(0), plotY(0)); context.lineTo(plotX(1), plotY(1)); context.stroke()
      context.setLineDash([])
      context.strokeStyle = COLORS[channel]
      context.lineWidth = 2
      context.beginPath()
      context.moveTo(plotX(0), plotY(map(0)))
      for (let i = 1; i <= WIDTH; i++) context.lineTo(plotX(i / WIDTH), plotY(map(i / WIDTH)))
      context.stroke()
      points.forEach(({ x, y }, i) => {
        context.fillStyle = i === selected ? COLORS[channel] : '#20242c'
        context.beginPath()
        context.arc(plotX(x), plotY(y), i === selected ? 5 : 4, 0, 2 * Math.PI)
        context.fill()
        context.stroke()
      })
    }
    draw()
    section.addEventListener('toggle', draw)
    return () => section.removeEventListener('toggle', draw)
  }, [bins, channel, map, points, selected])

  const coordinates = ({ currentTarget, clientX, clientY }: PointerEvent<HTMLCanvasElement>) => {
    const box = currentTarget.getBoundingClientRect()
    const x = ((clientX - box.left) * WIDTH / box.width - INSET) / (WIDTH - 2 * INSET)
    const y = (HEIGHT - INSET - (clientY - box.top) * HEIGHT / box.height) / (HEIGHT - 2 * INSET)
    return { x: normalized(x), y: normalized(y) }
  }
  const move = (event: PointerEvent<HTMLCanvasElement>) => {
    const active = gesture.current
    if (!active || active.pointerId !== event.pointerId) return
    onChange(movePoint(active.points, active.index, coordinates(event)), control)
  }
  const finish = (event: PointerEvent<HTMLCanvasElement>) => {
    if (gesture.current?.pointerId !== event.pointerId) return
    gesture.current = null
    history.finish()
  }
  const add = () => {
    let gap = 1
    for (let i = 2; i < points.length; i++) {
      if (points[i].x - points[i - 1].x > points[gap].x - points[gap - 1].x) gap = i
    }
    const x = normalized((points[gap - 1].x + points[gap].x) / 2)
    setSelection(gap)
    onChange({ points: [...points.slice(0, gap), { x, y: normalized(map(x)) }, ...points.slice(gap)] })
  }
  const remove = () => {
    setSelection(selected - 1)
    onChange({ points: points.filter((_, index) => index !== selected) })
  }

  return <>
    <canvas ref={canvas} className="photo-curve-graph" role="img" aria-label="曲线与输入直方图"
      width={WIDTH} height={HEIGHT} title="点击添加控制点，拖动调整输入和输出"
      data-histogram-channel={bins ? channel : undefined}
      onPointerDown={event => {
        if (event.button !== 0 || gesture.current || event.currentTarget.closest('fieldset:disabled')) return
        const target = coordinates(event)
        const box = event.currentTarget.getBoundingClientRect()
        let index = points.findIndex(({ x, y }) =>
          Math.hypot((x - target.x) * box.width, (y - target.y) * box.height) <= (event.pointerType === 'touch' ? 15 : 9))
        let initial = points
        const inserting = index < 0
        if (inserting) {
          index = points.findIndex(point => point.x > target.x)
          if (index <= 0 || points.length >= CURVE_POINT_LIMIT
            || target.x - points[index - 1].x < CURVE_MIN_DISTANCE
            || points[index].x - target.x < CURVE_MIN_DISTANCE) return
          initial = [...points.slice(0, index), target, ...points.slice(index)]
        }
        setSelection(index)
        gesture.current = { index, pointerId: event.pointerId, points: initial }
        event.currentTarget.setPointerCapture(event.pointerId)
        history.begin(control)
        if (inserting) onChange({ points: [...initial] }, control)
      }}
      onPointerMove={move} onPointerUp={finish} onPointerCancel={finish} onLostPointerCapture={finish} />
    <div className="photo-curve-caption"><span>曲线输入直方图</span><span>暗部 → 亮部</span></div>
    <div className="photo-advanced-select">
      <label htmlFor={pointId}>控制点</label>
      <select id={pointId} value={selected} onChange={event => setSelection(Number(event.target.value))}>
        {points.map(({ x }, i) => <option key={i} value={i}>{i + 1} · 输入 {(x * 100).toFixed(1)}%</option>)}
      </select>
    </div>
    {canRemove && <AdjustmentSlider control={control + '-x'} label="输入" value={point.x * 100}
      min={(points[selected - 1].x + CURVE_MIN_DISTANCE) * 100} max={(points[selected + 1].x - CURVE_MIN_DISTANCE) * 100}
      step={0.01} unit="%" onBegin={history.begin} onEnd={history.finish}
      onChange={x => onChange(movePoint(points, selected, { ...point, x: normalized(x / 100) }), control + '-x')} />}
    <AdjustmentSlider control={control + '-y'} label="输出" value={point.y * 100}
      min={0} max={100} step={0.01} unit="%" onBegin={history.begin} onEnd={history.finish}
      onChange={y => onChange(movePoint(points, selected, { ...point, y: normalized(y / 100) }), control + '-y')} />
    <div className="photo-curve-actions">
      <Button type="button" density="compact" variant="gray" disabled={points.length >= CURVE_POINT_LIMIT} onClick={add}>加点</Button>
      <Button type="button" density="compact" variant="gray" disabled={!canRemove} onClick={remove}>删除点</Button>
      <Button type="button" density="compact" variant="gray" disabled={!curve} onClick={onReset}>重置曲线</Button>
    </div>
  </>
}
