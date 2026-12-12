import { canvasGeometry } from './canvasGeometry'
import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { Button, Icon } from '@/components/ui'
import { editPixels, type ImageEdits } from '@/utils/imageEdit'
import { advancedOf, geometryOf, normalizeEdits } from '@/utils/imageEdit'
import { transformedSize, pixelCropBox, type Geometry } from '@/utils/imageGeometry'
import { CropOverlay } from './CropOverlay'
import type { CropSession } from './GeometryPanel'
import type { PhotoResource } from './imageResource'
import { useViewportCamera } from './useViewportCamera'
import { readHistogram, type Histogram } from './PhotoHistogram'
import { LocalMaskOverlay, type MaskLuminance } from './LocalMaskOverlay'
import type { CurveHistogram } from '@/utils/advancedImagePixels'
import type { BrushGroup, BrushSettings, BrushStroke, PointColor, SampleColor } from '@/utils/advancedImageEdits'
import { rasterizeBrush, unionBrushCoverage } from '@/utils/brushMask'
import { hasAutoBrushStrokes, makeBrushReference, type BrushReference } from '@/utils/brushAutoMask'
import { PointRangeOverlay } from './PointRangeOverlay'
import { BrushInteractionLayer } from './BrushInteractionLayer'
import { drawClippingWarnings, type ClippingWarnings } from './clippingWarnings'

function baselinePixels(base: PhotoResource, maxSide: number): ImageData {
  const scale = Math.min(1, maxSide / Math.max(base.width, base.height))
  const scratch = document.createElement('canvas')
  scratch.width = Math.max(1, Math.round(base.width * scale))
  scratch.height = Math.max(1, Math.round(base.height * scale))
  const context = scratch.getContext('2d', { willReadFrequently: true })
  if (!context) throw new Error('当前浏览器无法使用 Canvas 2D')
  context.drawImage(base.image, 0, 0, scratch.width, scratch.height)
  const result = context.getImageData(0, 0, scratch.width, scratch.height)
  scratch.width = scratch.height = 0
  return result
}

export function PhotoViewport({ base, edit, authoritative, crop, onCropChange, onCropCancel, identity, placeholder, status,
  comparing, onToggleCompare, onHistogram, curveHistogramEdit, onCurveHistogram, onPickColor, onCancelPick, pointRange,
  straightenGuide, showMaskAfterPick, brushInput, brushReview, clippingWarnings }: {
  base?: PhotoResource; identity?: number; placeholder?: ReactNode; status?: ReactNode; edit: ImageEdits; authoritative?: PhotoResource
  crop?: CropSession | null; onCropChange?: (crop: CropSession) => void; onCropCancel?: () => void
  comparing?: boolean; onToggleCompare?: () => void; onHistogram?: (histogram: Histogram) => void
  curveHistogramEdit?: ImageEdits; onCurveHistogram?: (histogram: CurveHistogram) => void
  onPickColor?: (color: SampleColor) => void; onCancelPick?: () => void; pointRange?: PointColor
  straightenGuide?: boolean
  showMaskAfterPick?: boolean
  brushInput?: { group: BrushGroup; settings: BrushSettings; commit: (stroke: BrushStroke) => void; stop: () => void; budget: number }
  brushReview?: BrushGroup
  clippingWarnings?: ClippingWarnings
}) {
  const cropping=!!crop
  const displayEdit=useMemo(()=>cropping ? {...normalizeEdits(edit),geometry:{...geometryOf(edit),crop:null}} : edit,[edit,cropping])
  const canvas = useRef<HTMLCanvasElement>(null)
  const clipping = useRef<HTMLCanvasElement>(null)
  const samplingCanvas = useRef<HTMLCanvasElement>(null)
  const cache = useRef<{ base: PhotoResource; full: ImageData; fast: ImageData } | null>(null)
  const histogramCache = useRef<{ base: PhotoResource; pixels: ImageData } | null>(null)
  const [error, setError] = useState('')
  const [pointError, setPointError] = useState('')
  const [analysis, setAnalysis] = useState<{ base: PhotoResource; key: string; color?: ImageData; luminance?: MaskLuminance }>()
  const [visibleMask, setVisibleMask] = useState<PhotoResource>()
  const [brushFrame, setBrushFrame] = useState<{ base: PhotoResource; geometry: string; reference?: BrushReference }>()
  const inspecting = !cropping && !comparing && !!(onPickColor || pointRange)
  const reviewingBrush = !cropping && !comparing && !inspecting && !brushInput && !!brushReview?.strokes.length
  const visibleClipping = !cropping && !inspecting && !brushInput && !reviewingBrush && (clippingWarnings?.shadows || clippingWarnings?.highlights)
    ? clippingWarnings : undefined
  const { linear_mask: linear, radial_mask: radial, luminance_mask: luminance,
    color_range_mask: colorRange, brush_masks: brushMasks } = advancedOf(edit)
  const hasMask = !cropping && !comparing && !!(linear || radial || luminance || colorRange
    || brushMasks.some(group => group.enabled && group.strokes.length))
  const showMask = hasMask && !inspecting && !brushInput && !reviewingBrush && !!base && visibleMask === base
  const needColor = inspecting || (showMask && !!colorRange)
  const needLuminance = showMask && !!luminance
  const analysisKey = needColor || needLuminance ? JSON.stringify({
    needColor, needLuminance, edit: edit.schema_version === 3 ? {
      ...edit, advanced: {
        ...edit.advanced, point_colors: [], color_range_mask: null, curves: {}, grading: {}, vignette: 0, grain: 0, glow: 0,
        ...(!needColor ? { linear_mask: null, radial_mask: null, luminance_mask: null, brush_masks: [], mixer: {} } : {}),
      },
    } : edit,
  }) : undefined
  const currentAnalysis = analysis?.base === base && analysis?.key === analysisKey ? analysis : undefined
  const pointPixels = inspecting ? currentAnalysis?.color : undefined
  const g = geometryOf(displayEdit)
  const fullWidth = base?.sourceWidth ?? base?.width ?? 640
  const fullHeight = base?.sourceHeight ?? base?.height ?? 480
  const [transformedWidth, transformedHeight] = transformedSize(fullWidth, fullHeight, g.rotation_quadrants)
  const [l,t,r,b] = pixelCropBox(transformedWidth, transformedHeight, g.crop)
  const { stage, camera, transform } = useViewportCamera(r-l, b-t, identity, cropping)
  const brushGeometry = useMemo(() => [r - l, b - t] as const, [r,l,b,t])
  const geometryKey = JSON.stringify(g)
  const autoBrush = brushInput?.settings.mode === 'paint' && brushInput.settings.autoMask
  const needsReference = autoBrush || hasAutoBrushStrokes(brushMasks)
  const currentBrushFrame = brushFrame?.base === base && brushFrame?.geometry === geometryKey ? brushFrame : undefined
  const brushReference = currentBrushFrame?.reference
  useEffect(() => {
    if (!base || !needsReference || currentBrushFrame) return
    const frame = requestAnimationFrame(() => {
      try {
        const source = cache.current?.base === base ? cache.current.full : baselinePixels(base, 1024)
        const pixels = canvasGeometry(source, JSON.parse(geometryKey) as Geometry, fullWidth, fullHeight)
        setBrushFrame({ base, geometry: geometryKey, reference: makeBrushReference(pixels, brushGeometry) })
      } catch {
        setBrushFrame({ base, geometry: geometryKey })
      }
    })
    return () => cancelAnimationFrame(frame)
  }, [base, needsReference, currentBrushFrame, geometryKey, brushGeometry, fullWidth, fullHeight])
  const reviewedStrokes = reviewingBrush ? brushReview?.strokes : undefined
  const brushCoverage = useMemo(() => {
    if (reviewedStrokes) return rasterizeBrush(reviewedStrokes, ...brushGeometry, brushReference)
    if (showMask) return unionBrushCoverage(brushMasks.filter(group => group.enabled), ...brushGeometry, brushReference)
  }, [reviewedStrokes, showMask, brushMasks, brushGeometry, brushReference])
  useEffect(() => {
    if (!base) return
    let frame = 0
    const draw = (refined: boolean) => {
      try {
        const element = canvas.current, context = element?.getContext('2d')
        if (!element || !context) throw new Error('当前浏览器无法使用 Canvas 2D')
        if (authoritative && !cropping) {
          element.width = authoritative.width; element.height = authoritative.height
          context.drawImage(authoritative.image, 0, 0)
          element.dataset.previewSource = comparing ? 'original' : 'server'
        } else {
          if (cache.current?.base !== base) cache.current = {
            base, full: baselinePixels(base, 1024), fast: baselinePixels(base, 512),
          }
          const pixels = refined ? cache.current.full : cache.current.fast
          const transformed=canvasGeometry(pixels,geometryOf(displayEdit),base.sourceWidth??base.width,base.sourceHeight??base.height)
          element.width = transformed.width; element.height = transformed.height
          const edited = editPixels(transformed.data, displayEdit, transformed.width, { brushGeometry, brushReference })
          context.putImageData(new ImageData(edited, transformed.width, transformed.height), 0, 0)
          element.dataset.previewSource = refined ? 'local-refined' : 'local-live'
        }
        if (onHistogram && (refined || authoritative)) {
          const histogram = readHistogram(element)
          if (histogram) onHistogram(histogram)
        }
        if (visibleClipping && clipping.current) drawClippingWarnings(element, clipping.current, visibleClipping)
        setError('')
      } catch (caught) { setError(caught instanceof Error ? caught.message : '照片渲染失败') }
    }
    frame = requestAnimationFrame(() => draw(false))
    const timer = authoritative && !cropping ? undefined : window.setTimeout(() => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => draw(true))
    }, 160)
    return () => { cancelAnimationFrame(frame); clearTimeout(timer) }
  }, [base, displayEdit, authoritative, cropping, comparing, onHistogram, brushGeometry, brushReference, visibleClipping])
  useEffect(() => {
    if (!base || !curveHistogramEdit || !onCurveHistogram || cropping) return
    const timer = window.setTimeout(() => {
      if (histogramCache.current?.base !== base) {
        try {
          histogramCache.current = { base, pixels: baselinePixels(base, 192) }
        } catch {
          // The preview path reports canvas failures without a second alert.
          return
        }
      }
      const geometry = geometryOf(curveHistogramEdit)
      const pixels = canvasGeometry(histogramCache.current.pixels, geometry, fullWidth, fullHeight)
      const [left, top, right, bottom] = pixelCropBox(...transformedSize(fullWidth, fullHeight, geometry.rotation_quadrants), geometry.crop)
      const histogram = { rgb: new Uint32Array(64), red: new Uint32Array(64), green: new Uint32Array(64), blue: new Uint32Array(64) }
      const input = curveHistogramEdit.schema_version === 3
        ? { ...curveHistogramEdit, advanced: { ...curveHistogramEdit.advanced, glow: 0 } } : curveHistogramEdit
      editPixels(pixels.data, input, pixels.width, {
        histogram, brushGeometry: [right - left, bottom - top],
        brushReference: JSON.stringify(geometry) === geometryKey ? brushReference : undefined,
      })
      onCurveHistogram(histogram)
    }, 100)
    return () => clearTimeout(timer)
  }, [base, curveHistogramEdit, onCurveHistogram, cropping, fullWidth, fullHeight, geometryKey, brushReference])
  useEffect(() => {
    if (!base || !analysisKey) return
    const frame = requestAnimationFrame(() => {
      try {
        const inputEdit = (JSON.parse(analysisKey) as { edit: ImageEdits }).edit
        const source = cache.current?.base === base ? cache.current.fast : baselinePixels(base, 512)
        const pixels = canvasGeometry(source, geometryOf(inputEdit), base.sourceWidth ?? base.width, base.sourceHeight ?? base.height)
        const { width, height } = pixels
        const values = needLuminance ? new Float32Array(width * height) : undefined
        const input = editPixels(pixels.data, inputEdit, width, {
          pointInput: needColor, localLuminance: values, brushGeometry, brushReference,
        })
        setAnalysis({ base, key: analysisKey, color: needColor ? new ImageData(input, width, height) : undefined,
          luminance: values ? { values, width, height } : undefined })
        setPointError('')
      } catch {
        setPointError('暂时无法读取颜色或亮度数据，请重新打开取色或叠层。')
      }
    })
    return () => cancelAnimationFrame(frame)
  }, [base, analysisKey, needColor, needLuminance, brushGeometry, brushReference])
  const picking = !!onPickColor
  useEffect(() => {
    if (!picking) return
    setPointError('')
    if (window.innerWidth <= 900) stage.current?.scrollIntoView({ block: 'start' })
    const cancel = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onCancelPick?.()
    }
    window.addEventListener('keydown', cancel)
    return () => window.removeEventListener('keydown', cancel)
  }, [picking, onCancelPick, stage])
  const stopBrush = brushInput?.stop
  const reviewId = reviewingBrush ? brushReview?.id : undefined
  useEffect(() => {
    if (reviewId && window.innerWidth <= 900) stage.current?.scrollIntoView({ block: 'start' })
  }, [reviewId, stage])
  useEffect(() => {
    if (!stopBrush) return
    if (window.innerWidth <= 900) stage.current?.scrollIntoView({ block: 'start' })
    const cancel = (event: KeyboardEvent) => {
      if (event.key === 'Escape') stopBrush()
    }
    window.addEventListener('keydown', cancel)
    return () => window.removeEventListener('keydown', cancel)
  }, [stage, stopBrush])
  useEffect(() => {
    if (!picking || !pointPixels) return
    samplingCanvas.current?.getContext('2d')?.putImageData(pointPixels, 0, 0)
  }, [picking, pointPixels])
  useEffect(() => () => { cache.current = null; histogramCache.current = null }, [])
  return <section aria-label="照片视口" className="photo-editor-viewport">
    <div ref={stage} className="photo-editor-stage" data-photo-viewport data-photo-id={identity} data-dragging={transform.dragging} data-ready={!!base}
      data-mode={cropping ? 'crop' : picking ? 'sample' : brushInput ? 'brush' : 'view'}
      style={{ touchAction: cropping ? 'auto' : 'none', '--photo-view-scale': transform.scale } as CSSProperties}
      onDoubleClick={() => { if (!cropping && !picking && !brushInput) camera.fit() }} onDragStart={event => event.preventDefault()}>
      <div className="photo-editor-image" style={{ width:r-l, height:b-t,
        transform:`translate(${transform.translateX}px, ${transform.translateY}px) scale(${transform.scale})` }}>
        <canvas ref={canvas} role="img" aria-label={comparing ? '原图预览' : '当前照片预览'} style={{ width:'100%',height:'100%' }} />
        {showMask && <LocalMaskOverlay linear={linear} radial={radial} luminance={luminance}
          luminanceData={currentAnalysis?.luminance} colorRange={colorRange} colorData={currentAnalysis?.color} brush={brushCoverage}/>}
        {base && visibleClipping && <canvas className="photo-mask-overlay photo-clipping-overlay" data-clipping-overlay
          ref={clipping} aria-hidden="true" />}
        {base && reviewingBrush && <LocalMaskOverlay brush={brushCoverage}/>}
        {base && brushInput && <BrushInteractionLayer key={brushInput.group.id} mask={brushInput.group}
          settings={brushInput.settings} geometry={brushGeometry} budget={brushInput.budget}
          reference={brushReference} commit={brushInput.commit}/>}
        {base && straightenGuide && !cropping && !comparing && !inspecting && !brushInput
          && <div className="photo-straighten-guide" aria-hidden="true" />}
        {inspecting && pointPixels && pointRange && <PointRangeOverlay pixels={pointPixels} sample={pointRange} />}
        {picking && pointPixels && <canvas ref={samplingCanvas} className="photo-mask-overlay"
          width={pointPixels.width} height={pointPixels.height} aria-hidden="true" />}
        {picking && <button className="photo-point-sampling" type="button" disabled={!pointPixels}
          aria-label="在照片上取样" onClick={event => {
            if (!pointPixels) return
            const box = event.currentTarget.getBoundingClientRect()
            const x = event.detail ? (event.clientX - box.left) / box.width : 0.5
            const y = event.detail ? (event.clientY - box.top) / box.height : 0.5
            const index = 4 * (
              Math.max(0, Math.min(pointPixels.height - 1, Math.floor(y * pointPixels.height))) * pointPixels.width
              + Math.max(0, Math.min(pointPixels.width - 1, Math.floor(x * pointPixels.width)))
            )
            const rgb: SampleColor = [pointPixels.data[index], pointPixels.data[index + 1], pointPixels.data[index + 2]]
            if (Math.max(...rgb) - Math.min(...rgb) < 8) {
              setPointError('这里接近灰色，请点取颜色更明显的区域。')
              return
            }
            if (showMaskAfterPick) setVisibleMask(base)
            onPickColor?.(rgb)
          }} />}
        {crop && onCropChange && onCropCancel && <CropOverlay crop={crop.rect} ratio={crop.ratio} width={transformedWidth} height={transformedHeight} onChange={rect=>onCropChange({...crop,rect})} onCancel={onCropCancel}/>}
      </div>
      {base && hasMask && !inspecting && !brushInput && !reviewingBrush && <Button className="photo-mask-toggle" variant="gray" size="sm" density="compact"
        aria-pressed={showMask} onClick={() => setVisibleMask(showMask ? undefined : base)}>蒙版叠加</Button>}
      {!base && <div className="photo-viewport-placeholder">{placeholder ?? '正在读取真实照片预览'}</div>}
      {picking && <div className="photo-point-instruction">
        <span role="status">{pointError || (pointPixels ? '点击照片选取颜色' : '正在准备取样')}</span>
        <Button type="button" variant="gray" size="sm" density="compact" onClick={onCancelPick}>取消取色</Button>
      </div>}
      {brushInput && <div className="photo-point-instruction">
        <span role="status">{!brushInput.budget ? '已达到笔迹上限'
          : autoBrush && !brushReference ? (currentBrushFrame ? '无法取样，可切换普通涂抹' : '正在准备自动蒙版')
            : `${brushInput.settings.mode === 'erase' ? '擦除' : autoBrush ? '自动蒙版' : '涂抹'} · ${brushInput.group.name}`}</span>
        <Button type="button" variant="gray" size="sm" density="compact" onClick={brushInput.stop}>退出画笔</Button>
      </div>}
    </div>
    <div className="photo-viewport-footer">
    <div className="photo-editor-zoom" role="group" aria-label="照片缩放" title={cropping ? '裁剪模式 · 拖动控制点调整裁剪' : '滚轮缩放 · 按住拖动平移 · 双击适应'}>
      <Button variant="gray" size="sm" density="compact" title="缩小照片" aria-label="缩小照片" disabled={!base || transform.scale <= camera.minimum()} onClick={() => camera.zoom(transform.scale / 1.25)}><Icon name="minus" /></Button>
      <Button className="photo-zoom-percent" variant="plain" size="sm" density="compact" aria-label={`当前缩放 ${(transform.scale * 100).toFixed(1)}%，点击恢复100%实际像素`}
        title="恢复100%实际像素" disabled={!base} onClick={() => camera.zoom(1)}>{(transform.scale * 100).toFixed(1)}%</Button>
      <Button variant="gray" size="sm" density="compact" title="放大照片" aria-label="放大照片" disabled={!base || transform.scale >= 8} onClick={() => camera.zoom(transform.scale * 1.25)}><Icon name="plus" /></Button>
      <Button variant="plain" size="sm" density="compact" title="适应视口，双击画布也可恢复" disabled={!base} onClick={camera.fit}>适应视口</Button>
      {onToggleCompare && <Button variant={comparing ? 'gray' : 'plain'} size="sm" density="compact"
        aria-pressed={!!comparing} disabled={!base || cropping || picking} onClick={onToggleCompare}>原图对照</Button>}
    </div>
    {status && <div className="photo-preview-indicator" role="status" title={typeof status === 'string' ? status : undefined}>{status}</div>}
    </div>
    {error && base && <p role="alert">{error}</p>}
    {pointError && showMask && (needColor || needLuminance) && <p role="alert">{pointError}</p>}
  </section>
}
