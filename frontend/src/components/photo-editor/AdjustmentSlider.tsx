import { useId } from 'react'

const RANGE_KEYS = ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End', 'PageUp', 'PageDown']

export function AdjustmentSlider({ control, label, value, min, max, step = 1, unit = '', description, onChange, onBegin, onEnd }: {
  control: string; label: string; value: number; min: number; max: number; step?: number; unit?: string; description?: string
  onChange: (value: number) => void; onBegin?: (control: string) => void; onEnd?: () => void
}) {
  const id = useId()
  const text = [value.toFixed(step < 0.1 ? 2 : step < 1 ? 1 : 0), unit].filter(Boolean).join(' ')
  return <div className="photo-editor-control" title={description}>
    <label htmlFor={id}>{label}</label>
    <output htmlFor={id}>{text}</output>
    <input id={id} className="photo-adjustment-slider" type="range" min={min} max={max} step={step}
      aria-valuetext={text} aria-description={description} value={value} onChange={event => onChange(Number(event.target.value))}
      onPointerDown={() => onBegin?.(control)} onPointerUp={onEnd} onPointerCancel={onEnd}
      onBlur={onEnd} onKeyDown={event => { if (RANGE_KEYS.includes(event.key)) onBegin?.(control) }}
      onKeyUp={onEnd} />
  </div>
}
