import { useId, useState, type MouseEvent } from 'react'
import { Button } from '@/components/ui'
import {
  NEUTRAL_MIX, POINT_COLOR_LIMIT, type PointColor, type SampleColor,
} from '@/utils/advancedImageEdits'
import { AdjustmentSlider } from './AdjustmentSlider'
import type { EditHistoryControls } from './useEditHistory'

export interface PointColorTools {
  start: (apply: (rgb: SampleColor) => void, mode?: 'mask') => void
  showRange: (index?: number) => void
  range?: number
}

export function restorePickerFocus(button: HTMLButtonElement) {
  requestAnimationFrame(() => {
    if (!button.isConnected) return
    if (window.innerWidth <= 900) button.scrollIntoView({ block: 'center' })
    button.focus({ preventScroll: true })
  })
}

const SETTINGS = [
  ['range', '匹配范围', 0, 100],
  ['hue', '点颜色色相', -100, 100],
  ['saturation', '点颜色饱和度', -100, 100],
  ['luminance', '点颜色明度', -100, 100],
] as const

export function PointColorPanel({ colors, history, tools, onChange }: {
  colors: readonly PointColor[]; history: EditHistoryControls; tools: PointColorTools
  onChange: (colors: readonly PointColor[], control?: string) => void
}) {
  const labelId = useId()
  const [selected, setSelected] = useState(0)
  const index = Math.min(selected, colors.length - 1)
  const sample = colors[index]
  const isShowing = tools.range !== undefined
  const select = (next: number) => {
    setSelected(next)
    if (isShowing) tools.showRange(next)
  }
  const add = ({ currentTarget }: MouseEvent<HTMLButtonElement>) => {
    tools.start(rgb => {
      onChange([...colors, { ...NEUTRAL_MIX, rgb, range: 50 }])
      setSelected(colors.length)
      restorePickerFocus(currentTarget)
    })
  }
  return <>
    {sample && <div className="photo-point-swatches" role="group" aria-labelledby={labelId}>
      <span id={labelId}>颜色样本</span>
      {colors.map(({ rgb }, i) => <button key={i} type="button" aria-pressed={i === index}
        title={`样本 ${i + 1} · RGB ${rgb.join(', ')}`} aria-label={`样本 ${i + 1}，RGB ${rgb.join('、')}`}
        onClick={() => select(i)}><span style={{ backgroundColor: `rgb(${rgb.join(' ')})` }} /></button>)}
    </div>}
    <div className="photo-point-actions">
      <Button type="button" density="compact" variant="gray" onClick={add} disabled={colors.length >= POINT_COLOR_LIMIT}>从照片取色</Button>
      {sample && <Button type="button" density="compact" variant="gray" aria-pressed={isShowing}
        onClick={() => tools.showRange(isShowing ? undefined : index)}>显示匹配</Button>}
    </div>
    {sample && <>
      {SETTINGS.map(([key, label, min, max]) => {
        const control = `point-color-${index}-${key}`
        return <AdjustmentSlider key={control} control={control} label={label} min={min} max={max} value={sample[key]}
          onBegin={history.begin} onEnd={history.finish}
          onChange={value => onChange(colors.map((color, i) => i === index ? { ...color, [key]: value } : color), control)} />
      })}
      <Button type="button" density="compact" variant="gray" onClick={() => {
        const next = colors.filter((_, i) => i !== index)
        const selected = Math.max(0, Math.min(index, next.length - 1))
        setSelected(selected)
        if (isShowing) tools.showRange(next.length ? selected : undefined)
        onChange(next)
      }}>删除样本</Button>
    </>}
  </>
}
