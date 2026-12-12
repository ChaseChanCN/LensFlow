import { Button, Icon } from '@/components/ui'
import { advancedOf, geometryOf, normalizeEdits, withAdvanced, type ImageEdits } from '@/utils/imageEdit'
import { aspectCrop, flipGeometry, identityGeometry, rotateGeometry, type CropRect } from '@/utils/imageGeometry'
import { AdjustmentSlider } from './AdjustmentSlider'
import type { EditHistoryControls } from './useEditHistory'

export interface CropSession { rect: CropRect; ratio: number | null }
export function GeometryPanel({ edit, onChange, crop, onCrop, width, height, history, onGuideToggle }: {
  edit: ImageEdits; onChange: (edit: ImageEdits) => void; crop: CropSession | null
  onCrop: (crop: CropSession | null) => void; width: number; height: number
  history?: Pick<EditHistoryControls, 'begin' | 'change' | 'finish'>; onGuideToggle?: (open: boolean) => void
}) {
  const g = geometryOf(edit)
  const apply = (geometry: typeof g) => onChange({ ...normalizeEdits(edit), geometry })
  const straighten = (degrees: number): ImageEdits => ({
    ...withAdvanced(edit, { ...advancedOf(edit) }),
    geometry: { ...g, straighten_degrees: degrees },
  })
  return <section className="photo-editor-controls photo-geometry-controls" aria-label="几何调整">
    <h2>几何调整</h2>
    <div className="photo-geometry-buttons" role="group" aria-label="旋转与翻转">
      <Button density="compact" variant="gray" title="左旋 90°" aria-label="左旋 90°" disabled={!!crop}
        leftIcon={<Icon name="rotateLeft" />} onClick={() => apply(rotateGeometry(g, -1))}>90°</Button>
      <Button density="compact" variant="gray" title="右旋 90°" aria-label="右旋 90°" disabled={!!crop}
        leftIcon={<Icon name="rotateRight" />} onClick={() => apply(rotateGeometry(g, 1))}>90°</Button>
      <Button density="compact" variant="gray" title="旋转 180°" aria-label="旋转 180°" disabled={!!crop}
        leftIcon={<Icon name="rotateHalf" />} onClick={() => apply(rotateGeometry(g, 2))}>180°</Button>
      <Button density="compact" variant="gray" title="水平翻转" aria-label="水平翻转" aria-pressed={g.flip_horizontal} disabled={!!crop}
        leftIcon={<Icon name="flipHorizontal" />} onClick={() => apply(flipGeometry(g, 'horizontal'))}>水平</Button>
      <Button density="compact" variant="gray" title="垂直翻转" aria-label="垂直翻转" aria-pressed={g.flip_vertical} disabled={!!crop}
        leftIcon={<Icon name="flipVertical" />} onClick={() => apply(flipGeometry(g, 'vertical'))}>垂直</Button>
      <Button density="compact" variant="plain" title="重置几何" aria-label="重置几何" disabled={!!crop}
        leftIcon={<Icon name="reset" />} onClick={() => apply(identityGeometry())}>重置</Button>
    </div>
    <div className="photo-crop-buttons">
      <Button density="compact" variant="gray" aria-label="裁剪照片" title={crop ? '退出裁剪，放弃本次裁剪框' : '裁剪照片'}
        aria-pressed={!!crop} aria-controls={crop ? 'photo-crop-controls' : undefined} leftIcon={<Icon name="crop" />}
        onClick={() => onCrop(crop ? null : { rect: g.crop ? { ...g.crop } : { x: 0, y: 0, width: 1, height: 1 }, ratio: null })}>裁剪照片</Button>
      <Button density="compact" variant="plain" disabled={!!crop || !g.crop} onClick={() => apply({ ...g, crop: null })}>重置裁剪</Button>
    </div>
    {crop && <div id="photo-crop-controls" className="photo-crop-options">
      <label htmlFor="crop-ratio">裁剪比例</label>
      <select id="crop-ratio" value={crop.ratio ?? 'free'} onChange={event => {
        const ratio = event.target.value === 'free' ? null : Number(event.target.value)
        onCrop({ ratio, rect: aspectCrop(crop.rect, ratio, width, height) })
      }}>
        <option value="free">自由比例</option><option value="1">1:1</option><option value={3 / 2}>3:2</option>
        <option value={4 / 3}>4:3</option><option value={16 / 9}>16:9</option>
      </select>
      <p className="photo-editor-note">拖动控制点调整 · Esc 取消 · 方向键微调</p>
      <div className="photo-crop-buttons">
        <Button density="compact" variant="tinted" onClick={() => { apply({ ...g, crop: crop.rect }); onCrop(null) }}>应用裁剪</Button>
        <Button density="compact" variant="plain" onClick={() => onCrop(null)}>取消裁剪</Button>
      </div>
    </div>}
    <details className="photo-tool-help photo-straighten" onToggle={event => onGuideToggle?.(event.currentTarget.open)}>
      <summary>细角度拉正</summary>
      <fieldset disabled={!!crop}>
        <AdjustmentSlider control="straighten" label="拉正角度" value={g.straighten_degrees ?? 0}
          min={-45} max={45} step={0.1} unit="°" onBegin={history?.begin} onEnd={history?.finish}
          onChange={degrees => {
            const next = straighten(degrees)
            if (history) history.change(next, 'straighten'); else onChange(next)
          }}/>
        <Button type="button" variant="plain" density="compact" disabled={!g.straighten_degrees}
          onClick={() => onChange(straighten(0))}>重置拉正</Button>
        <p className="photo-editor-note">自动放大画面以填满四角。</p>
      </fieldset>
    </details>
    <details className="photo-tool-help"><summary>操作说明</summary><p className="photo-editor-note">旋转和翻转在裁剪前执行，已有裁剪随内容一起变换。原图不变。</p></details>
  </section>
}
