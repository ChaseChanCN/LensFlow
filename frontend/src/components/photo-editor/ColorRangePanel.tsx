import type { MouseEvent } from 'react'
import { Button } from '@/components/ui'
import { DEFAULT_COLOR_RANGE, POINT_COLOR_LIMIT, type ColorRangeMask } from '@/utils/advancedImageEdits'
import { AdjustmentSlider } from './AdjustmentSlider'
import { restorePickerFocus, type PointColorTools } from './PointColorPanel'
import type { EditHistoryControls } from './useEditHistory'

const CONTROLS = [
  { key: 'range', label: '颜色范围宽度', min: 0, max: 100, unit: '%' },
  { key: 'feather', label: '颜色范围羽化', min: 5, max: 100, unit: '%' },
  { key: 'exposure_ev', label: '颜色范围曝光', min: -2, max: 2, step: 0.1, unit: 'EV' },
  { key: 'temperature', label: '颜色范围色温', min: -100, max: 100 },
] as const

export function ColorRangePanel({ mask, history, tools, change }: {
  mask: ColorRangeMask | null; history: EditHistoryControls; tools: PointColorTools
  change: (mask: ColorRangeMask | null, control?: string) => void
}) {
  const takeSample = ({ currentTarget }: MouseEvent<HTMLButtonElement>) => {
    tools.start(rgb => {
      const samples = mask?.samples ?? []
      if (!samples.some(sample => sample.every((value, i) => value === rgb[i]))) {
        change({ ...(mask ?? DEFAULT_COLOR_RANGE), samples: [...samples, rgb] })
      }
      restorePickerFocus(currentTarget)
    }, 'mask')
  }
  return <>
    {mask && <div className="photo-point-swatches" role="group" aria-label="蒙版颜色样本">
      <span>颜色样本</span>
      {mask.samples.map((rgb, index) => <button key={`${index}-${rgb.join('-')}`} type="button"
        aria-label={`移除颜色样本 ${index + 1}`} title={`移除样本 · RGB ${rgb.join(', ')}`}
        onClick={() => {
          const samples = mask.samples.filter((_, i) => i !== index)
          change(samples.length ? { ...mask, samples } : null)
        }}>
        <span style={{ backgroundColor: `rgb(${rgb.join(' ')})` }} />
      </button>)}
    </div>}
    <Button type="button" density="compact" variant="gray" onClick={takeSample}
      disabled={(mask?.samples.length ?? 0) >= POINT_COLOR_LIMIT}>为蒙版取色</Button>
    {mask && <div className="photo-color-range-adjustments">
      {CONTROLS.map(({ key, ...limit }) => {
        const control = 'color-range-' + key
        return <AdjustmentSlider key={control} control={control} value={mask[key]} {...limit}
          onBegin={history.begin} onEnd={history.finish}
          onChange={value => change({ ...mask, [key]: value }, control)}/>
      })}
      <div className="photo-history-buttons">
        <Button type="button" density="compact" variant="gray" aria-pressed={mask.invert}
          onClick={() => change({ ...mask, invert: !mask.invert })}>反转颜色范围</Button>
        <Button type="button" density="compact" variant="gray" onClick={() => change(null)}>移除颜色蒙版</Button>
      </div>
    </div>}
  </>
}
