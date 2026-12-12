import { useEffect, useRef, useState } from 'react'
import { Button, Input, Modal, Select, Textarea } from '@/components/ui'
import {
  getStudioAsset, type StudioCatalogDraft, type StudioProjectDraft, type StudioProjectEdit,
  type ProjectAvailabilityAction, type ShootingPlan,
} from '@/api/studioStorefront'
import { shootingPlanRows } from '@/utils/shootingPlan'
import { MAX_STUDIO_PROJECTS, categoryOrder, moved, newEntryId, projectContent, projectEntries, same } from './studioWorkbench'

export type AttachStudioFiles = (files: File[], attach: (ids: string[]) => void) => void
const MAX_SAMPLES = 6

export function StudioAssetImage({ id, alt, lazy = false }: { id: string; alt: string; lazy?: boolean }) {
  const [url, setUrl] = useState('')
  const [failed, setFailed] = useState(false)
  const frame = useRef<HTMLSpanElement>(null)
  useEffect(() => {
    const controller = new AbortController()
    let objectUrl = ''
    function load() {
      getStudioAsset(id, controller.signal).then(blob => {
        if (controller.signal.aborted) return
        objectUrl = URL.createObjectURL(blob)
        setUrl(objectUrl)
      }).catch(() => {
        if (!controller.signal.aborted) setFailed(true)
      })
    }
    let observer: IntersectionObserver | undefined
    if (lazy && frame.current && typeof IntersectionObserver !== 'undefined') {
      observer = new IntersectionObserver(entries => {
        if (!entries.some(entry => entry.isIntersecting)) return
        observer?.disconnect()
        load()
      }, { rootMargin: '120px' })
      observer.observe(frame.current)
    } else load()
    return () => {
      observer?.disconnect()
      controller.abort()
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [id, lazy])
  return <span ref={frame} className="storefront-asset-content">{url && !failed
    ? <img className="storefront-image" src={url} alt={alt} onError={() => setFailed(true)} />
    : <span className="storefront-image-status">{failed ? '图片暂不可用' : '正在读取图片'}</span>}</span>
}

export function StudioFileInput({ label, multiple, disabled, onFiles }: {
  label: string
  multiple?: boolean
  disabled?: boolean
  onFiles: (files: File[]) => void
}) {
  return <Input label={label} type="file" accept="image/jpeg,image/png,image/webp" multiple={multiple}
    disabled={disabled} onChange={event => {
      const selected = Array.from(event.currentTarget.files || [])
      event.currentTarget.value = ''
      if (selected.length) onFiles(selected)
    }} />
}

function ProjectPhotos({ ids, name, change, upload }: {
  ids: string[]
  name: string
  change: (update: (ids: string[]) => string[]) => void
  upload: AttachStudioFiles
}) {
  return <div className="space-y-2">
    <StudioFileInput label="样片" multiple disabled={ids.length >= MAX_SAMPLES} onFiles={files => {
      upload(files.slice(0, MAX_SAMPLES - ids.length), uploaded => change(current => [...current, ...uploaded]))
    }} />
    <p className="text-caption text-label-muted">最多 {MAX_SAMPLES} 张。第一张用于分类列表，支持 JPG、PNG、WebP，单张最多 10 MB。</p>
    {!!ids.length && <ol className="storefront-media-grid">
      {ids.map((id, index) => <li key={id} className="storefront-media-tile">
        <div className="storefront-media-frame"><StudioAssetImage id={id} alt={`${name || '项目'}样片 ${index + 1}`} /></div>
        <div className="storefront-media-controls">
          {index === 0
            ? <span className="text-caption text-label-muted">列表封面</span>
            : <Button type="button" size="sm" variant="plain" aria-label={`将样片 ${index + 1} 设为封面`}
              onClick={() => change(current => moved(current, index, 0))}>设为封面</Button>}
          <Button type="button" size="sm" variant="plain" disabled={index === 0} aria-label={`前移样片 ${index + 1}`}
            onClick={() => change(current => moved(current, index, index - 1))}>前移</Button>
          <Button type="button" size="sm" variant="plain" disabled={index === ids.length - 1} aria-label={`后移样片 ${index + 1}`}
            onClick={() => change(current => moved(current, index, index + 1))}>后移</Button>
          <Button type="button" size="sm" variant="plain" aria-label={`移除样片 ${index + 1}`}
            onClick={() => change(current => current.filter(item => item !== id))}>移除</Button>
        </div>
      </li>)}
    </ol>}
  </div>
}

const statusLabels = {
  open: '开放预约', paused: '暂停预约', withdrawn: '已下架', archived: '已归档', draft: '未发布',
}
type ProjectStatus = keyof typeof statusLabels

function projectStatus(project: StudioProjectDraft, live?: StudioProjectDraft): ProjectStatus {
  if (live) return live.listed ? 'open' : 'paused'
  return project.retired ?? 'draft'
}

function emptyProject(): StudioProjectDraft {
  return {
    id: newEntryId(), name: '', introduction: '', shooting_guide: '', delivery_notes: '',
    sample_asset_ids: [], listed: false, plan: null,
  }
}

const emptyPlan: ShootingPlan = {
  quote_mode: 'consultation', price_fen: null, format: '', duration_minutes: null,
  participants: '', makeup: '', wardrobe: '', retouched_count: null, delivery_days: null,
}

function ShootingPlanFields({ plan, change }: {
  plan?: ShootingPlan | null
  change: (plan: ShootingPlan | null) => void
}) {
  const [price, setPrice] = useState(plan?.price_fen == null ? '' : String(plan.price_fen / 100))
  if (!plan) return <Button type="button" variant="tinted" onClick={() => change(emptyPlan)}>填写预约方案</Button>
  const update = (field: keyof ShootingPlan, value: string | number | null) => change({ ...plan, [field]: value })
  return <fieldset className="studio-plan-fields space-y-3">
    <legend className="text-form-label font-semibold">预约方案</legend>
    <div className="storefront-input-grid">
      <Select label="报价方式" value={plan.quote_mode} onChange={event => {
        const quote_mode = event.target.value as ShootingPlan['quote_mode']
        if (quote_mode === 'consultation') setPrice('')
        change({ ...plan, quote_mode, price_fen: quote_mode === 'consultation' ? null : plan.price_fen })
      }}>
        <option value="consultation">按需求报价</option>
        <option value="fixed">固定价</option>
        <option value="starting_at">起步价</option>
      </Select>
      {plan.quote_mode !== 'consultation' && <Input label="金额（元）" inputMode="decimal" value={price}
        maxLength={10} placeholder="例如 299.90" onChange={event => {
          const value = event.target.value
          setPrice(value)
          update('price_fen', /^\d+(\.\d{0,2})?$/.test(value) ? Math.round(Number(value) * 100) : null)
        }} />}
      <Input label="拍摄形式" value={plan.format} maxLength={50} placeholder="例如棚拍、外景或上门"
        onChange={event => update('format', event.target.value)} />
      <Input label="拍摄时长（分钟）" type="number" min={1} max={1440} step={1} value={plan.duration_minutes ?? ''}
        onChange={event => update('duration_minutes', event.target.value ? event.target.valueAsNumber : null)} />
      <Input label="适合人数" value={plan.participants} maxLength={50} placeholder="例如 2–5 人"
        onChange={event => update('participants', event.target.value)} />
      <Input label="妆造" value={plan.makeup} maxLength={200} onChange={event => update('makeup', event.target.value)} />
      <Input label="服装" value={plan.wardrobe} maxLength={200} onChange={event => update('wardrobe', event.target.value)} />
      <Input label="精修成片（张）" type="number" min={0} max={1000} step={1} value={plan.retouched_count ?? ''}
        onChange={event => update('retouched_count', event.target.value ? event.target.valueAsNumber : null)} />
      <Input label="选片后交付（工作日）" type="number" min={1} max={365} step={1} value={plan.delivery_days ?? ''}
        onChange={event => update('delivery_days', event.target.value ? event.target.valueAsNumber : null)} />
    </div>
    <Button type="button" variant="plain" size="sm" onClick={() => { setPrice(''); change(null) }}>移除结构化方案</Button>
  </fieldset>
}

export function StudioProjectPreview({ project, categoryName }: {
  project: StudioProjectDraft
  categoryName: string
}) {
  const rows = shootingPlanRows(project.plan)
  return <div className="space-y-4">
    <div>
      <p className="text-caption text-label-muted">{categoryName}</p>
      <h3 className="text-heading-lg font-semibold">{project.name || '未命名项目'}</h3>
    </div>
    {project.sample_asset_ids.length > 0 && <div className="storefront-media-grid">
      {project.sample_asset_ids.map((id, index) => <div className="storefront-media-frame" key={id}>
        <StudioAssetImage id={id} alt={'项目样片 ' + (index + 1)} />
      </div>)}
    </div>}
    {rows.length > 0 && <dl className="studio-plan-summary">
      {rows.map(([label, value]) => <div key={label}>
        <dt className="text-caption text-label-muted">{label}</dt><dd>{value}</dd>
      </div>)}
    </dl>}
    <div><h4 className="font-semibold">项目介绍</h4><p className="storefront-preview-text">{project.introduction}</p></div>
    <div><h4 className="font-semibold">怎么拍</h4><p className="storefront-preview-text">{project.shooting_guide}</p></div>
    {project.delivery_notes && <div><h4 className="font-semibold">交付说明</h4><p className="storefront-preview-text">{project.delivery_notes}</p></div>}
  </div>
}

export function StudioCatalogEditor({
  catalog, published, edits, onEdit, onDiscard, onSave, onAvailability, openCategories, upload, busy, error,
}: {
  catalog: StudioCatalogDraft
  published: StudioCatalogDraft | null
  edits: Record<string, StudioProjectEdit>
  onEdit: (edit: StudioProjectEdit) => void
  onDiscard: (id: string) => void
  onSave: (edit: StudioProjectEdit, publish: boolean) => Promise<boolean>
  onAvailability: (id: string, action: ProjectAvailabilityAction) => void
  openCategories: () => void
  upload: AttachStudioFiles
  busy: boolean
  error: string
}) {
  const [query, setQuery] = useState('')
  const [categoryFilter, setCategoryFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [projectId, setProjectId] = useState('')
  const [review, setReview] = useState(false)
  const [formError, setFormError] = useState('')
  const [retire, setRetire] = useState<{ id: string; name: string; action: 'withdraw' | 'archive' }>()
  const saved = new Map(projectEntries(catalog).map(entry => [entry.project.id, entry]))
  const live = new Map(projectEntries(published).map(entry => [entry.project.id, entry]))
  const rows = new Map([...live, ...saved, ...Object.entries(edits)])
  const activeCount = Array.from(rows.values()).filter(({ project }) => project.retired !== 'archived').length
  const categoryOptions = categoryOrder(catalog.categories).filter(category => !!category.name)
  const categoryNames = new Map([...(published?.categories ?? []), ...catalog.categories].map(category => [category.id, category.name]))
  const active = rows.get(projectId)
  const project = active?.project
  const needle = query.trim().toLocaleLowerCase()
  const visible = Array.from(rows.values()).filter(entry => {
    const { project, categoryId } = entry
    return (!needle || project.name.toLocaleLowerCase().includes(needle))
      && (!categoryFilter || categoryFilter === categoryId)
      && (!statusFilter || statusFilter === projectStatus(project, live.get(project.id)?.project))
  })

  function open(id: string) {
    setFormError('')
    setReview(false)
    setProjectId(id)
  }

  function update(patch: Partial<StudioProjectDraft>) {
    if (active) onEdit({ ...active, project: { ...active.project, ...patch } })
  }

  function validate(publish: boolean) {
    if (!active || !project || !categoryOptions.some(category => category.id === active.categoryId)) {
      return '请先保存项目所属的拍摄分类。'
    }
    if (!project.name.trim()) return '请填写项目名称。'
    if (project.plan && project.plan.quote_mode !== 'consultation'
        && (project.plan.price_fen == null || project.plan.price_fen > 100_000_000)) return '请填写有效的项目金额。'
    if (publish && (!project.introduction.trim() || !project.shooting_guide.trim() || !project.sample_asset_ids.length)) {
      return '发布前请补齐项目介绍、拍摄说明和至少一张样片。'
    }
    return ''
  }

  async function save(publish: boolean) {
    const message = validate(publish)
    setFormError(message)
    if (!message && active && await onSave(active, publish)) setProjectId('')
  }

  function startReview() {
    const message = validate(true)
    setFormError(message)
    if (!message) setReview(true)
  }

  return <section className="storefront-panel" aria-label="拍摄项目管理">
    <div className="storefront-project-toolbar">
      <div className="storefront-project-filters">
        <Input label="按项目名称搜索" type="search" value={query} maxLength={50}
          onChange={event => setQuery(event.target.value)} />
        <Select label="拍摄分类" value={categoryFilter} onChange={event => setCategoryFilter(event.target.value)}>
          <option value="">全部分类</option>
          {categoryOptions.map(category => <option key={category.id} value={category.id}>
            {category.parent_id ? '　' : ''}{category.name}
          </option>)}
        </Select>
        <Select label="预约状态" value={statusFilter} onChange={event => setStatusFilter(event.target.value)}>
          <option value="">全部状态</option>
          {Object.entries(statusLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </Select>
      </div>
      {categoryOptions.length > 0
        ? <Button type="button" variant="tinted" effect="glass" disabled={activeCount >= MAX_STUDIO_PROJECTS} onClick={() => {
          const project = emptyProject()
          onEdit({ categoryId: categoryFilter || categoryOptions[0].id, project })
          open(project.id)
        }}>新增项目</Button>
        : <Button type="button" variant="tinted" onClick={openCategories}>添加拍摄分类</Button>}
    </div>
    {visible.length === 0
      ? <p className="text-body-sm text-label-muted">{rows.size ? '没有符合条件的项目。' : '创建并保存拍摄分类后即可新增项目。'}</p>
      : <ul className="storefront-project-list" aria-label="拍摄项目列表">
        {visible.map(entry => {
          const { categoryId, project } = entry
          const publishedEntry = live.get(project.id)
          const status = projectStatus(project, publishedEntry?.project)
          const label = project.name || '未命名项目'
          const sample = project.sample_asset_ids[0]
          const hasUpdate = publishedEntry && (categoryId !== publishedEntry.categoryId
            || !same(projectContent(project), projectContent(publishedEntry.project)))
          return <li key={project.id} className="storefront-project-row">
            <div className="storefront-project-identity">
              <div className="storefront-project-thumb">
                {sample ? <StudioAssetImage key={sample} id={sample} alt="" lazy /> : <span>样片</span>}
              </div>
              <div className="min-w-0">
                <h3 className="font-medium">{label}</h3>
                <p className="text-caption text-label-muted">{categoryNames.get(categoryId)} · {project.sample_asset_ids.length} 张样片</p>
              </div>
            </div>
            <div className="space-y-1">
              <span className="storefront-project-status" data-state={status}>{statusLabels[status]}</span>
              {edits[project.id] ? <p className="text-caption text-label-muted">有未保存修改</p>
                : hasUpdate && <p className="text-caption text-label-muted">有更新待发布</p>}
            </div>
            <div className="storefront-project-actions">
              {status === 'archived'
                ? <Button type="button" size="sm" variant="tinted" onClick={() => onAvailability(project.id, 'restore')}>恢复为草稿</Button>
                : <Button type="button" size="sm" variant="plain" aria-label={'编辑' + label} onClick={() => open(project.id)}>编辑</Button>}
              {status === 'open' && <Button type="button" size="sm" variant="gray" aria-label={'暂停' + label + '的预约'}
                onClick={() => onAvailability(project.id, 'pause')}>暂停预约</Button>}
              {status === 'paused' && <Button type="button" size="sm" variant="tinted" aria-label={'恢复' + label + '的预约'}
                onClick={() => onAvailability(project.id, 'resume')}>恢复预约</Button>}
              {status !== 'archived' && (saved.has(project.id) || publishedEntry) && <details className="studio-row-actions">
                <summary>更多</summary>
                {publishedEntry && <Button type="button" size="sm" variant="plain"
                  onClick={() => setRetire({ id: project.id, name: label, action: 'withdraw' })}>从门店下架</Button>}
                <Button type="button" size="sm" variant="plain"
                  onClick={() => setRetire({ id: project.id, name: label, action: 'archive' })}>归档项目</Button>
              </details>}
            </div>
          </li>
        })}
      </ul>}
    {project && active && <Modal isOpen title="编辑拍摄项目" size="lg" onClose={() => { if (!busy) setProjectId('') }}
      footer={review ? <>
        <Button type="button" variant="plain" disabled={busy} onClick={() => setReview(false)}>返回编辑</Button>
        <Button type="button" effect="glass" disabled={busy} onClick={() => void save(true)}>确认发布项目</Button>
      </> : <>
        <Button type="button" variant="plain" disabled={busy} onClick={() => setProjectId('')}>返回门店管理</Button>
        {edits[project.id] && <Button type="button" variant="plain" disabled={busy} onClick={() => {
          onDiscard(project.id)
          setProjectId('')
        }}>放弃本次修改</Button>}
        <Button type="button" variant="gray" disabled={busy || !edits[project.id]} onClick={() => void save(false)}>保存项目草稿</Button>
        <Button type="button" disabled={busy} onClick={startReview}>预览与发布</Button>
      </>}>
      {(formError || error) && <p role="alert" className="mb-3 text-error-label">{formError || error}</p>}
      {review ? <>
        <p className="mb-3 text-body-sm text-label-muted">本次发布「{project.name}」。{live.get(project.id)?.project.listed === false
          ? '发布后继续暂停预约，恢复预约可在项目列表操作。' : '发布后可接受预约。'}</p>
        <StudioProjectPreview project={project} categoryName={
          published?.categories.find(category => category.id === active.categoryId)?.name
          ?? categoryNames.get(active.categoryId) ?? ''
        } />
      </> : <fieldset className="min-w-0 space-y-4" disabled={busy} aria-label="拍摄项目内容">
        <div className="storefront-input-grid">
          <Input label="项目名称" maxLength={50} value={project.name} onChange={event => update({ name: event.target.value })} />
          <Select label="所属分类" value={active.categoryId}
            onChange={event => onEdit({ ...active, categoryId: event.target.value })}>
            {categoryOptions.map(category => <option key={category.id} value={category.id}>
              {category.parent_id ? '　' : ''}{category.name}
            </option>)}
          </Select>
        </div>
        <Textarea label="项目介绍" rows={3} maxLength={2000} value={project.introduction}
          placeholder="介绍题材、风格和适合的人群" onChange={event => update({ introduction: event.target.value })} />
        <Textarea label="怎么拍" rows={3} maxLength={2000} value={project.shooting_guide}
          onChange={event => update({ shooting_guide: event.target.value })} />
        <ShootingPlanFields key={project.id} plan={project.plan} change={plan => update({ plan })} />
        <Textarea label="交付说明（选填）" rows={3} maxLength={2000} value={project.delivery_notes ?? ''}
          onChange={event => update({ delivery_notes: event.target.value })} />
        <ProjectPhotos ids={project.sample_asset_ids} name={project.name}
          change={edit => update({ sample_asset_ids: edit(project.sample_asset_ids) })} upload={upload} />
      </fieldset>}
    </Modal>}
    {retire && <Modal isOpen title={retire.action === 'archive' ? '归档项目' : '从门店下架'}
      onClose={() => setRetire(undefined)} footer={<>
        <Button type="button" variant="plain" onClick={() => setRetire(undefined)}>取消</Button>
        <Button type="button" onClick={() => {
          onAvailability(retire.id, retire.action)
          setRetire(undefined)
        }}>{retire.action === 'archive' ? '确认归档' : '确认下架'}</Button>
      </>}>
      <p>「{retire.name}」将从顾客端撤下。已提交的预约仍可查询。</p>
    </Modal>}
  </section>
}
