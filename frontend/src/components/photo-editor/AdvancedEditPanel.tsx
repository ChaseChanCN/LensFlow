import { useId, useState, type ReactNode } from 'react'
import { Button } from '@/components/ui'
import {
  ADVANCED_LIMITS, COLOR_BANDS, CURVE_CHANNELS, DEFAULT_ADVANCED, DEFAULT_MASK, DEFAULT_RADIAL_MASK, DEFAULT_LUMINANCE_MASK,
  NEUTRAL_GRADE, NEUTRAL_MIX, TONE_BANDS,
  type AdvancedControl, type AdvancedEdits, type ColorBand, type CurveChannel,
  type LinearMask, type LuminanceMask, type RadialMask, type ToneBand,
} from '@/utils/advancedImageEdits'
import { advancedOf, DEFAULT_EDITS, pasteGlobalEdits, withAdvanced, type ImageEdits } from '@/utils/imageEdit'
import type { CurveHistogram } from '@/utils/advancedImagePixels'
import { AdjustmentSlider } from './AdjustmentSlider'
import { CurveEditor } from './CurveEditor'
import { PointColorPanel, type PointColorTools } from './PointColorPanel'
import { CustomPresetPanel } from './CustomPresetPanel'
import { useAuthStore } from '@/stores/auth'
import { ColorRangePanel } from './ColorRangePanel'
import { BrushMaskPanel, type BrushTools } from './BrushMaskPanel'
import type { EditHistoryControls } from './useEditHistory'

const PRESETS = [
  { label: '柔和人像', basic: { contrast: -8, saturation: -8 }, advanced: { highlights: -28, shadows: 20, temperature: 6, texture: -14 } },
  { label: '通透风景', basic: { contrast: 10, saturation: 3 }, advanced: { highlights: -22, shadows: 14, vibrance: 22, clarity: 14, dehaze: 12 } },
  { label: '高反差黑白', basic: { contrast: 28, saturation: -100 }, advanced: { highlights: -8, blacks: -12, clarity: 18, vignette: -20 } },
] as const

function ToolSection({ label, children, onToggle }: { label: string; children: ReactNode; onToggle?: (open: boolean) => void }) {
  return <details className="photo-editor-controls photo-advanced-section" onToggle={onToggle ? event => onToggle(event.currentTarget.open) : undefined}>
    <summary>{label}</summary>
    <div className="photo-advanced-content">{children}</div>
  </details>
}

function SelectTool<K extends string>({ label, options, value, onChange }: {
  label: string; options: readonly [K, string][]; value: K; onChange: (value: K) => void
}) {
  const id = useId()
  return <div className="photo-advanced-select">
    <label htmlFor={id}>{label}</label>
    <select id={id} value={value} onChange={event => onChange(event.target.value as K)}>
      {options.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
    </select>
  </div>
}

export function AdvancedEditPanel({ edit, history, curveHistogram, onCurveToggle, pointTools, brushTools }: {
  edit: ImageEdits; history: EditHistoryControls; curveHistogram?: CurveHistogram; onCurveToggle?: (open: boolean) => void
  pointTools?: PointColorTools
  brushTools?: BrushTools
}) {
  const advanced = advancedOf(edit)
  const userId = useAuthStore(state => state.user?.id)
  const [curve, setCurve] = useState<CurveChannel>('rgb')
  const [band, setBand] = useState<ColorBand>('red')
  const [tone, setTone] = useState<ToneBand>('shadows')
  const mix = advanced.mixer[band] ?? NEUTRAL_MIX
  const grade = advanced.grading[tone] ?? NEUTRAL_GRADE
  const range = (control: string, label: string, value: number, min: number, max: number,
    update: (value: number) => Partial<AdvancedEdits>, step = 1, unit = '', description?: string) =>
    <AdjustmentSlider key={control} control={control} label={label} value={value} min={min} max={max} step={step} unit={unit}
      description={description}
      onChange={value => history.change(withAdvanced(edit, { ...advanced, ...update(value) }), control)}
      onBegin={history.begin} onEnd={history.finish} />
  const scalar = (key: AdvancedControl) => {
    const [min, max, label] = ADVANCED_LIMITS[key]
    const unit = key === 'glow' || key === 'glow_threshold' ? '%' : ''
    const description = key === 'glow_threshold' ? '亮度达到阈值后逐渐产生辉光'
      : key === 'glow_radius' ? '控制光晕在照片中的扩散距离'
        : key === 'glow_warmth' ? '正值暖化光晕，负值冷却光晕' : undefined
    return range(key, label, advanced[key], min, max, value => ({ [key]: value }), 1, unit, description)
  }
  const tuning = (label: string, active: number, keys: readonly AdvancedControl[]) =>
    <details className="photo-tuning">
      <summary>{label}</summary>
      <fieldset disabled={!active}>{keys.map(scalar)}</fieldset>
    </details>
  const mask = advanced.linear_mask
  const radial = advanced.radial_mask
  const luminance = advanced.luminance_mask
  const maskRange = (key: keyof LinearMask, label: string, min: number, max: number, step = 1, unit = '') =>
    mask && range(`mask-${key}`, label, mask[key], min, max, value => ({ linear_mask: { ...mask, [key]: value } }), step, unit)
  const radialRange = (key: Exclude<keyof RadialMask, 'invert'>, label: string, min: number, max: number, step = 1, unit = '%') =>
    radial && range(`radial-${key}`, label, radial[key], min, max, value => ({ radial_mask: { ...radial, [key]: value } }), step, unit)
  const luminanceRange = (key: Exclude<keyof LuminanceMask, 'invert'>, label: string, min: number, max: number, step = 1, unit = '%') =>
    luminance && range(`luminance-${key}`, label, luminance[key], min, max,
      value => ({ luminance_mask: { ...luminance, [key]: value } }), step, unit)

  return <>
    <ToolSection label="光线进阶">
      {(['highlights', 'shadows', 'whites', 'blacks'] as const).map(scalar)}
    </ToolSection>
    <ToolSection label="白平衡与色彩">
      {(['temperature', 'tint', 'vibrance'] as const).map(scalar)}
    </ToolSection>
    <ToolSection label="通道曲线" onToggle={onCurveToggle}>
      <SelectTool label="曲线通道" options={Object.entries(CURVE_CHANNELS) as [CurveChannel, string][]} value={curve} onChange={setCurve} />
      <CurveEditor key={curve} channel={curve} curve={advanced.curves[curve]} histogram={curveHistogram} history={history}
        onChange={(points, control) => {
          const next = withAdvanced(edit, { ...advanced, curves: { ...advanced.curves, [curve]: points } })
          if (control) history.change(next, control); else history.apply(next)
        }} onReset={() => {
        const curves = { ...advanced.curves }
        delete curves[curve]
        history.apply(withAdvanced(edit, { ...advanced, curves }))
      }} />
    </ToolSection>
    <ToolSection label="分色 HSL">
      <SelectTool label="色带" options={(Object.keys(COLOR_BANDS) as ColorBand[]).map(key => [key, COLOR_BANDS[key][0]])}
        value={band} onChange={setBand} />
      {([['hue', '色相偏移'], ['saturation', '分色饱和度'], ['luminance', '分色明度']] as const).map(([key, label]) =>
        range(`mix-${band}-${key}`, label, mix[key], -100, 100,
          value => ({ mixer: { ...advanced.mixer, [band]: { ...mix, [key]: value } } })))}
    </ToolSection>
    {pointTools && <ToolSection label="点颜色" onToggle={open => { if (!open) pointTools.showRange() }}>
      <PointColorPanel colors={advanced.point_colors} history={history} tools={pointTools}
        onChange={(point_colors, control) => {
          const next = withAdvanced(edit, { ...advanced, point_colors })
          if (control) history.change(next, control); else history.apply(next)
        }} />
    </ToolSection>}
    <ToolSection label="分区色彩分级">
      <SelectTool label="色调区域" options={Object.entries(TONE_BANDS) as [ToneBand, string][]} value={tone} onChange={setTone} />
      {range(`grade-${tone}-hue`, '分级色相', grade.hue, 0, 360,
        value => ({ grading: { ...advanced.grading, [tone]: { ...grade, hue: value } } }), 1, '°')}
      {range(`grade-${tone}-saturation`, '分级强度', grade.saturation, 0, 100,
        value => ({ grading: { ...advanced.grading, [tone]: { ...grade, saturation: value } } }), 1, '%')}
      {scalar('grading_blending')}
      {scalar('grading_balance')}
      <p className="photo-editor-note">混合控制三段着色的过渡宽度。平衡向左偏阴影，向右偏高光。</p>
    </ToolSection>
    <ToolSection label="效果">
      {(['texture', 'clarity', 'dehaze', 'vignette'] as const).map(scalar)}
      {tuning('暗角精调', advanced.vignette, ['vignette_midpoint', 'vignette_feather', 'vignette_roundness', 'vignette_highlights'])}
      {scalar('glow')}
      {tuning('辉光精调', advanced.glow, ['glow_radius', 'glow_threshold', 'glow_warmth'])}
      {scalar('grain')}
      {tuning('颗粒精调', advanced.grain, ['grain_size', 'grain_roughness'])}
    </ToolSection>
    <ToolSection label="细节">
      {scalar('sharpening')}
      {tuning('锐化精调', advanced.sharpening, ['sharpening_radius', 'sharpening_detail', 'sharpening_masking'])}
      {scalar('luminance_noise')}
      {tuning('明度降噪精调', advanced.luminance_noise, ['luminance_noise_detail', 'luminance_noise_contrast'])}
      {scalar('color_noise')}
      {tuning('色彩降噪精调', advanced.color_noise, ['color_noise_detail', 'color_noise_smoothness'])}
    </ToolSection>
    <ToolSection label="局部调整 · 线性渐变">
      {mask ? <>
        <p className="photo-editor-note">0° 从左侧渐变，90° 从顶部渐变。</p>
        {maskRange('angle', '渐变方向', 0, 360, 1, '°')}
        {maskRange('position', '渐变中心', 0, 100, 1, '%')}
        {maskRange('feather', '过渡宽度', 5, 100, 1, '%')}
        {maskRange('exposure_ev', '局部曝光', -2, 2, 0.1, 'EV')}
        {maskRange('temperature', '局部色温', -100, 100)}
        <Button type="button" density="compact" variant="gray"
          onClick={() => history.apply(withAdvanced(edit, { ...advanced, linear_mask: null }))}>移除渐变</Button>
      </> : <Button type="button" density="compact" variant="gray"
        onClick={() => history.apply(withAdvanced(edit, { ...advanced, linear_mask: { ...DEFAULT_MASK } }))}>添加线性渐变</Button>}
    </ToolSection>
    <ToolSection label="局部调整 · 径向渐变">
      {radial ? <>
        {radialRange('center_x', '横向中心', 0, 100)}
        {radialRange('center_y', '纵向中心', 0, 100)}
        {radialRange('radius_x', '横向半径', 5, 100)}
        {radialRange('radius_y', '纵向半径', 5, 100)}
        {radialRange('angle', '椭圆角度', 0, 360, 1, '°')}
        {radialRange('feather', '径向羽化', 5, 100)}
        {radialRange('exposure_ev', '径向曝光', -2, 2, 0.1, 'EV')}
        {radialRange('temperature', '径向色温', -100, 100, 1, '')}
        <div className="photo-history-buttons">
          <Button type="button" density="compact" variant="gray" aria-pressed={radial.invert}
            onClick={() => history.apply(withAdvanced(edit, { ...advanced, radial_mask: { ...radial, invert: !radial.invert } }))}>反转蒙版</Button>
          <Button type="button" density="compact" variant="gray"
            onClick={() => history.apply(withAdvanced(edit, { ...advanced, radial_mask: null }))}>移除径向渐变</Button>
        </div>
      </> : <Button type="button" density="compact" variant="gray"
        onClick={() => history.apply(withAdvanced(edit, { ...advanced, radial_mask: { ...DEFAULT_RADIAL_MASK } }))}>添加径向渐变</Button>}
    </ToolSection>
    <ToolSection label="局部调整 · 亮度范围">
      {luminance ? <>
        {luminanceRange('lower', '亮度下限', 0, luminance.upper - 1)}
        {luminanceRange('upper', '亮度上限', luminance.lower + 1, 100)}
        {luminanceRange('feather', '亮度范围羽化', 5, 100)}
        {luminanceRange('exposure_ev', '亮度范围曝光', -2, 2, 0.1, 'EV')}
        {luminanceRange('temperature', '亮度范围色温', -100, 100, 1, '')}
        <div className="photo-history-buttons">
          <Button type="button" density="compact" variant="gray" aria-pressed={luminance.invert}
            onClick={() => history.apply(withAdvanced(edit, { ...advanced, luminance_mask: { ...luminance, invert: !luminance.invert } }))}>反转亮度范围</Button>
          <Button type="button" density="compact" variant="gray"
            onClick={() => history.apply(withAdvanced(edit, { ...advanced, luminance_mask: null }))}>移除亮度蒙版</Button>
        </div>
      </> : <Button type="button" density="compact" variant="gray"
        onClick={() => history.apply(withAdvanced(edit, { ...advanced, luminance_mask: { ...DEFAULT_LUMINANCE_MASK } }))}>添加亮度范围蒙版</Button>}
    </ToolSection>
    {pointTools && <ToolSection label="局部调整 · 颜色范围">
      <ColorRangePanel mask={advanced.color_range_mask} history={history} tools={pointTools}
        change={(color_range_mask, control) => {
          const next = withAdvanced(edit, { ...advanced, color_range_mask })
          if (control) history.change(next, control); else history.apply(next)
        }}/>
    </ToolSection>}
    {brushTools && <ToolSection label="局部调整 · 画笔" onToggle={open => {
      if (!open) {
        brushTools.stop()
        brushTools.review(false)
      }
    }}>
      <BrushMaskPanel tools={brushTools} groups={advanced.brush_masks} history={history}
        change={(brush_masks, control) => {
          const next = withAdvanced(edit, { ...advanced, brush_masks })
          if (control) history.change(next, control); else history.apply(next)
        }}/>
    </ToolSection>}
    <ToolSection label="调色预设">
      <p className="photo-editor-note">预设替换全局调色，可一步撤销。</p>
      <div className="photo-preset-buttons">
        {PRESETS.map(preset => <Button key={preset.label} density="compact" variant="gray" type="button"
          onClick={() => history.apply(pasteGlobalEdits(
            withAdvanced({ ...DEFAULT_EDITS, ...preset.basic }, { ...DEFAULT_ADVANCED, ...preset.advanced }), edit,
          ))}>{preset.label}</Button>)}
      </div>
      {userId !== undefined && <CustomPresetPanel key={userId} userId={userId} edit={edit} onApply={history.apply}/>}
    </ToolSection>
  </>
}
