import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import type { Photo } from '@/api/photos'
import { Button, ErrorState, LoadingState } from '@/components/ui'
import { advancedOf, DEFAULT_EDITS, geometryOf, globalEditSnapshot, isZeroEdit, pasteGlobalEdits, type ImageEdits } from '@/utils/imageEdit'
import { GeometryPanel, type CropSession } from './GeometryPanel'
import { transformedSize } from '@/utils/imageGeometry'
import { AdjustmentControls } from './EditorAdjustments'
import { useEditHistory } from './useEditHistory'
import { PhotoViewport } from './PhotoViewport'
import { usePhotoResource } from './usePhotoResource'
import { useServerPreview } from './useServerPreview'
import { usePhotoDraft } from './usePhotoDraft'
import type { DraftState } from './DraftSession'
import { DraftStatus } from './DraftStatus'
import { UnsavedChangesGuard } from './UnsavedChangesGuard'
import { SaveRenditionButton } from './SaveRenditionButton'
import { ExportPhotoButton } from './ExportPhotoButton'
import { PhotoAnalysisPanel } from './PhotoAnalysisPanel'
import { PhotoHistogram, type Histogram } from './PhotoHistogram'
import type { ClippingWarnings } from './clippingWarnings'
import type { CurveHistogram } from '@/utils/advancedImagePixels'
import type { BrushSettings, BrushStroke, SampleColor } from '@/utils/advancedImageEdits'
import { brushPointBudget } from '@/utils/brushMask'
import type { PointColorTools } from './PointColorPanel'
import type { BrushTools } from './BrushMaskPanel'
import { useAuthStore } from '@/stores/auth'
import { BatchColorDialog, type BatchColorTargets } from './BatchColorDialog'
import { imageErrorMessage } from '@/api/imageEdit'
import './photo-editor.css'

const NO_CLIPPING_WARNINGS: ClippingWarnings = { shadows: false, highlights: false }
const DEFAULT_BRUSH_SETTINGS: BrushSettings = {
  mode: 'paint', size: 12, feather: 60, flow: 100, density: 100, autoMask: false, tolerance: 45,
}

export function PhotoWorkbench({ photo, orderId, filename, position, sidebar, metadataReady = true, metadataError, onRetryMetadata,
  onPreviewReady, onReturn, returnLabel = '← 返回订单', batchTargets }: {
  photo: Pick<Photo,'id'>; orderId: number; filename?: string; position?: string; sidebar?: ReactNode | ((draft: DraftState) => ReactNode); metadataReady?: boolean
  metadataError?: unknown; onRetryMetadata?: () => void; onPreviewReady?: () => void; onReturn?: () => void; returnLabel?: string
  batchTargets?: BatchColorTargets
}) {
  const userId = useAuthStore(state => state.user?.id)
  const base = usePhotoResource(photo.id, metadataReady)
  const { state: draft, session } = usePhotoDraft(photo.id, base.resource?.sourceSha256)
  const identity = useMemo(() => ({ photoId: photo.id, epoch: draft.historyEpoch, source: draft.source_sha256 }),
    [photo.id, draft.historyEpoch, draft.source_sha256])
  const [cropState, setCropState] = useState<{ identity: typeof identity; crop: CropSession | null }>()
  const [comparison, setComparison] = useState<typeof identity>()
  const [histogramState, setHistogramState] = useState<{ identity: typeof identity; histogram: Histogram }>()
  const [clippingState, setClippingState] = useState<{ identity: typeof identity; warnings: ClippingWarnings }>()
  const warnings = clippingState?.identity === identity ? clippingState.warnings : NO_CLIPPING_WARNINGS
  const onHistogram = useCallback((histogram: Histogram) => setHistogramState({ identity, histogram }), [identity])
  const [curvePanel, setCurvePanel] = useState<typeof identity>()
  const [straightenPanel, setStraightenPanel] = useState<typeof identity>()
  const [curveState, setCurveState] = useState<{ identity: typeof identity; histogram: CurveHistogram }>()
  const onCurveHistogram = useCallback((histogram: CurveHistogram) => setCurveState({ identity, histogram }), [identity])
  const [pointPicker, setPointPicker] = useState<{ identity: typeof identity; apply: (color: SampleColor) => void; mode?: 'mask' }>()
  const [pointRange, setPointRange] = useState<{ identity: typeof identity; index: number }>()
  const [brush, setBrush] = useState<{ identity: typeof identity; id: string; commit: (stroke: BrushStroke) => void }>()
  const [brushSelection, setBrushSelection] = useState<{ identity: typeof identity; id: string }>()
  const [brushReview, setBrushReview] = useState<typeof identity>()
  const [brushPreferences, setBrushPreferences] = useState(DEFAULT_BRUSH_SETTINGS)
  const [copied, setCopied] = useState<{ orderId: number; userId?: number; photoId: number; name: string; edit: ImageEdits }>()
  const clipboard = copied?.orderId === orderId && copied.userId === userId ? copied : undefined
  const [batch, setBatch] = useState<typeof identity>()
  const cancelPick = useCallback(() => setPointPicker(undefined), [])
  const stopBrush = useCallback(() => setBrush(undefined), [])
  const crop = cropState?.identity === identity ? cropState.crop : null
  const setCrop = (value: CropSession | null) => {
    if (value) {
      setComparison(undefined)
      cancelPick()
      stopBrush()
      setBrushReview(undefined)
      setPointRange(undefined)
    }
    setCropState({ identity, crop: value })
  }
  const sourceBlocked = draft.status === 'source-conflict'
  const ready = metadataReady && !!base.resource?.sourceSha256 && draft.ready && !sourceBlocked
  const edit = ready ? draft.parameters : { ...DEFAULT_EDITS }
  const comparing = ready && comparison === identity && !crop
  const picker = ready && !crop && pointPicker?.identity === identity ? pointPicker : undefined
  const brushMasks = advancedOf(edit).brush_masks
  const selectedId = brushSelection?.identity === identity ? brushSelection.id : undefined
  const brushGroup = brushMasks.find(group => group.id === selectedId) ?? brushMasks[0]
  const brushSettings = !brushGroup?.strokes.length && brushPreferences.mode === 'erase'
    ? { ...brushPreferences, mode: 'paint' as const } : brushPreferences
  const brushMode = ready && !crop && !comparing && !picker && brush?.identity === identity
    && brushGroup?.enabled && brush.id === brushGroup.id ? brush : undefined
  const updateEdits = useCallback((next: ImageEdits) => {
    if (brush?.identity === identity && !advancedOf(next).brush_masks.some(group => group.id === brush.id && group.enabled)) {
      stopBrush()
    }
    session.update(next)
  }, [brush, identity, session, stopBrush])
  const brushTools: BrushTools = {
    settings: brushSettings, configure: setBrushPreferences, selected: brushGroup, active: !!brushMode, stop: stopBrush,
    select: id => {
      if (id !== brushGroup?.id) stopBrush()
      setBrushSelection({ identity, id })
    },
    reviewing: brushReview === identity,
    review: visible => {
      if (visible) {
        setComparison(undefined)
        setPointRange(undefined)
      }
      setBrushReview(visible ? identity : undefined)
    },
    start: (id, commit) => {
      cancelPick()
      setComparison(undefined)
      setPointRange(undefined)
      setBrush({ identity, id, commit })
    },
  }
  const range = ready && !picker && !crop && !comparing && pointRange?.identity === identity ? pointRange.index : undefined
  const pointTools: PointColorTools = {
    range,
    start: (apply, mode) => {
      stopBrush()
      setBrushReview(undefined)
      setComparison(undefined)
      setPointRange(undefined)
      setPointPicker({ identity, apply, mode })
    },
    showRange: index => {
      if (index !== undefined) {
        setComparison(undefined)
        stopBrush()
        setBrushReview(undefined)
      }
      setPointRange(index === undefined ? undefined : { identity, index })
    },
  }
  const server = useServerPreview(photo.id, edit, ready && !crop ? base.resource : undefined)
  useEffect(() => {
    if (ready && (server.status === 'synced' || server.status === 'error')) onPreviewReady?.()
  }, [ready, server.status, onPreviewReady])
  const [width,height] = transformedSize(base.resource?.sourceWidth ?? base.resource?.width ?? 640,
    base.resource?.sourceHeight ?? base.resource?.height ?? 480, geometryOf(edit).rotation_quadrants)
  const placeholder = metadataError ? <ErrorState title={imageErrorMessage(metadataError)} onRetry={onRetryMetadata}/>
    : base.error ? <ErrorState title={base.error} onRetry={base.retry}/>
      : base.resource && !base.resource.sourceSha256 ? <ErrorState title="无法核对预览原图指纹" onRetry={base.retry}/>
        : sourceBlocked ? <Button onClick={base.retry}>重新检查源照片</Button>
          : <LoadingState label={!metadataReady ? '正在加载照片元数据' : !base.resource ? '正在读取真实照片预览' : '正在恢复草稿'}/>
  return <div className="photo-workbench-v2 photo-workbench-v3">
    <UnsavedChangesGuard dirty={draft.dirty || !!crop}/>
    <header className="workbench-topbar">
      <div className="workbench-photo-heading">
        <div className="workbench-breadcrumb">
          <Button size="sm" density="compact" variant="plain" onClick={onReturn}>{returnLabel}</Button>
          <span aria-hidden="true">/</span><span>订单 #{orderId}</span><span aria-hidden="true">/</span><span>修图</span>
        </div>
        <h1 title={filename}><span className="workbench-photo-sequence">照片 {position ?? `#${photo.id}`}</span>
          <span aria-hidden="true">·</span><span className="workbench-filename">{filename ?? '正在读取照片信息'}</span></h1>
      </div>
      <div className="workbench-save-area">
        <SaveRenditionButton key={photo.id} orderId={orderId} photoId={photo.id} draft={draft} session={session} disabled={!ready || !!crop}
          draftStatus={<DraftStatus state={draft} session={session} compact />} />
      </div>
    </header>
    <div className="workbench-columns">
      {typeof sidebar === 'function' ? sidebar(draft) : sidebar}
      <div className="workbench-preview" aria-label="照片编辑工作区">
        <PhotoViewport identity={photo.id} base={ready ? base.resource : undefined} edit={comparing ? DEFAULT_EDITS : edit}
          authoritative={ready ? comparing ? base.resource : server.resource ?? (isZeroEdit(edit) ? base.resource : undefined) : undefined}
          comparing={comparing} onToggleCompare={() => {
            stopBrush()
            setBrushReview(undefined)
            setComparison(comparing ? undefined : identity)
          }} onHistogram={onHistogram}
          curveHistogramEdit={ready && curvePanel === identity ? edit : undefined} onCurveHistogram={onCurveHistogram}
          onPickColor={picker ? color => { picker.apply(color); cancelPick() } : undefined}
          onCancelPick={cancelPick} pointRange={range === undefined ? undefined : advancedOf(edit).point_colors[range]}
          showMaskAfterPick={picker?.mode === 'mask'}
          brushInput={brushMode && brushGroup ? {
            group: brushGroup, settings: brushSettings, commit: brushMode.commit, stop: stopBrush, budget: brushPointBudget(brushMasks),
          } : undefined}
          brushReview={ready && brushReview === identity ? brushGroup : undefined}
          clippingWarnings={warnings}
          crop={crop} onCropChange={setCrop} onCropCancel={() => setCrop(null)} placeholder={placeholder}
          straightenGuide={ready && straightenPanel === identity}
          status={ready ? comparing ? '正在查看原图' : server.status === 'synced' ? '已显示服务端校对结果'
            : server.status === 'error' ? '本地预览 · 服务端校对失败' : '本地预览 · 等待校对' : '正在准备当前照片'} />
        {server.error && <div role="alert">{server.error} <Button size="sm" variant="plain" onClick={server.retry}>重试校对</Button></div>}
      </div>
      <aside className="workbench-tools" aria-label="修图工具" tabIndex={0}>
        {ready && histogramState?.identity === identity && <PhotoHistogram histogram={histogramState.histogram} warnings={warnings}
          onToggle={channel => setClippingState(current => {
            const active = current?.identity === identity ? current.warnings : NO_CLIPPING_WARNINGS
            return { identity, warnings: { ...active, [channel]: !active[channel] } }
          })} />}
        <ToolPanels key={`${photo.id}:${draft.historyEpoch}:${draft.source_sha256}`} edit={edit} disabled={!ready || !!picker}
          update={updateEdits} crop={crop} setCrop={setCrop} width={width} height={height}
          curveHistogram={curveState?.identity === identity ? curveState.histogram : undefined}
          onCurveToggle={open => setCurvePanel(open ? identity : undefined)} pointTools={pointTools} brushTools={brushTools}
          onStraightenToggle={open => setStraightenPanel(open ? identity : undefined)}
          clipboard={clipboard} onCopy={() => setCopied({
            orderId, userId, photoId: photo.id, name: filename ?? `照片 #${photo.id}`, edit: globalEditSnapshot(edit),
          })} onBatch={batchTargets ? () => setBatch(identity) : undefined}/>
        <details className="workbench-secondary-export"><summary>更多操作</summary>
          {ready && !crop && <ExportPhotoButton photoId={photo.id} edit={edit}/>}</details>
        <PhotoAnalysisPanel key={`${orderId}:${photo.id}`} photoId={photo.id} orderId={orderId} metadataReady={metadataReady} />
      </aside>
    </div>
    {batch === identity && ready && clipboard && batchTargets && <BatchColorDialog
      targets={batchTargets} orderId={orderId} activeId={photo.id} source={clipboard} onClose={() => setBatch(undefined)}/>}
  </div>
}
function ToolPanels({ edit, disabled, update, crop, setCrop, width, height, curveHistogram, onCurveToggle,
  onStraightenToggle, pointTools, brushTools, clipboard, onCopy, onBatch }: {
  edit: ImageEdits; disabled: boolean; update: (edit: ImageEdits) => void; crop: CropSession | null
  setCrop: (value: CropSession | null) => void; width: number; height: number
  curveHistogram?: CurveHistogram; onCurveToggle: (open: boolean) => void
  onStraightenToggle: (open: boolean) => void
  pointTools: PointColorTools; clipboard?: { name: string; edit: ImageEdits }; onCopy: () => void; onBatch?: () => void
  brushTools: BrushTools
}) {
  const history = useEditHistory(edit, update, !disabled && !crop)
  return <fieldset disabled={disabled}>
    <GeometryPanel edit={edit} onChange={history.apply} crop={crop} onCrop={setCrop} width={width} height={height}
      history={history} onGuideToggle={onStraightenToggle}/>
    <fieldset disabled={!!crop}>
      <section className="photo-editor-controls" aria-label="复制与粘贴调色">
        <div className="photo-point-actions">
          <Button type="button" density="compact" variant="gray" onClick={onCopy}>复制调色</Button>
          <Button type="button" density="compact" variant="gray" disabled={!clipboard}
            onClick={() => {
              if (!clipboard) return
              pointTools.showRange()
              history.apply(pasteGlobalEdits(clipboard.edit, edit))
            }}>粘贴调色</Button>
        </div>
        {onBatch && <Button className="photo-batch-trigger" type="button" density="compact" variant="gray"
          disabled={!clipboard} onClick={onBatch}>批量粘贴调色</Button>}
        {clipboard && <p className="photo-color-clipboard" role="status" title={clipboard.name}>已复制 {clipboard.name}</p>}
      </section>
      <AdjustmentControls edit={edit} controls={history} curveHistogram={curveHistogram}
        onCurveToggle={onCurveToggle} pointTools={pointTools} brushTools={brushTools}/>
    </fieldset>
  </fieldset>
}
