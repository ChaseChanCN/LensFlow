import { Button, Icon } from '@/components/ui'
import { DEFAULT_EDITS, EDIT_LIMITS, type EditControl, type ImageEdits } from '@/utils/imageEdit'
import { AdjustmentSlider } from './AdjustmentSlider'

export function EditPanel({ edit, onChange, onControlChange, onGestureStart, onGestureEnd }: {
  edit: ImageEdits; onChange: (edit: ImageEdits) => void
  onControlChange?: (edit: ImageEdits, control: EditControl) => void
  onGestureStart?: (control: string) => void; onGestureEnd?: () => void
}) {
  return <section className="photo-editor-controls" aria-label="基础调整">
    <h2>基础调整</h2>
    {(Object.keys(EDIT_LIMITS) as EditControl[]).map(key => {
      const limit = EDIT_LIMITS[key]
      return <AdjustmentSlider key={key} control={key} value={edit[key]} {...limit} onChange={value => {
        const next = { ...edit, [key]: value }
        if (onControlChange) onControlChange(next, key); else onChange(next)
      }} onBegin={onGestureStart} onEnd={onGestureEnd} />
    })}
    <Button variant="plain" density="compact" className="photo-reset-all" type="button" leftIcon={<Icon name="reset" />}
      onClick={() => onChange({ ...DEFAULT_EDITS })}>重置全部调整</Button>
  </section>
}
