import { useState } from 'react'
import { Button, Input, Select, Textarea } from '@/components/ui'
import type { StudioDesign, StudioModule, StudioProjectEdit } from '@/api/studioStorefront'
import { StudioAssetImage, StudioFileInput, type AttachStudioFiles } from './StudioCatalogEditor'
import { moduleLabels, moved } from './studioWorkbench'

export function StudioDesignEditor({ design, onChange, upload, assetIds, liveProjects, phone, dirty, onSave, onPreview }: {
  design: StudioDesign
  onChange: (design: StudioDesign) => void
  upload: AttachStudioFiles
  assetIds: string[]
  liveProjects: StudioProjectEdit[]
  phone?: string | null
  dirty: boolean
  onSave: (publish: boolean) => void
  onPreview: () => void
}) {
  const [featured, setFeatured] = useState('')
  const [asset, setAsset] = useState('')
  const [showLibrary, setShowLibrary] = useState(false)
  const [libraryLimit, setLibraryLimit] = useState(12)
  const liveNames = new Map(liveProjects.map(entry => [entry.project.id, entry.project.name]))
  const spareModules = (Object.keys(moduleLabels) as StudioModule[]).filter(module => !design.modules.includes(module))
  const availableProjects = liveProjects.filter(entry => !design.featured_project_ids.includes(entry.project.id))
  const library = assetIds.filter(id => !design.gallery_asset_ids.includes(id))
  const edit = (patch: Partial<StudioDesign>) => onChange({ ...design, ...patch })

  return <section className="storefront-panel" aria-label="门店装修">
    <div className="studio-section-header">
      <div>
        <h2 className="text-heading-md font-semibold">门店装修</h2>
        <p className="text-body-sm text-label-muted">添加展示模块并调整顺序。重点推荐从已公开的项目中选择。</p>
      </div>
      <Button type="button" variant="tinted" onClick={onPreview}>预览装修</Button>
    </div>
    <div className="studio-module-layout">
      <div className="space-y-3">
        <ol className="studio-module-list" aria-label="门店模块顺序">
          {design.modules.map((module, index) => <li key={module} className="storefront-sort-row">
            <span className="font-medium">{moduleLabels[module]}</span>
            <div className="flex flex-wrap gap-1">
              <Button type="button" size="sm" variant="plain" disabled={index === 0}
                aria-label={'前移' + moduleLabels[module]} onClick={() => edit({ modules: moved(design.modules, index, index - 1) })}>前移</Button>
              <Button type="button" size="sm" variant="plain" disabled={index === design.modules.length - 1}
                aria-label={'后移' + moduleLabels[module]} onClick={() => edit({ modules: moved(design.modules, index, index + 1) })}>后移</Button>
              <Button type="button" size="sm" variant="plain" aria-label={'隐藏' + moduleLabels[module]}
                onClick={() => edit({ modules: design.modules.filter(item => item !== module) })}>隐藏</Button>
            </div>
          </li>)}
        </ol>
        {spareModules.length > 0 && <div className="flex flex-wrap gap-2">
          {spareModules.map(module => <Button key={module} type="button" size="sm" variant="tinted"
            onClick={() => edit({ modules: [...design.modules, module] })}>添加{moduleLabels[module]}</Button>)}
        </div>}
      </div>
      <div className="min-w-0 space-y-5">
        {design.modules.includes('introduction') && <div className="space-y-3">
          <Textarea label="公开介绍" rows={3} maxLength={2000} value={design.introduction}
            onChange={event => edit({ introduction: event.target.value })} />
          <Input label="门店地址（选填）" maxLength={200} value={design.address}
            onChange={event => edit({ address: event.target.value })} />
          {phone && <p className="text-body-sm text-label-muted">公开联系电话 {phone}</p>}
        </div>}
        {design.modules.includes('cover') && <div className="space-y-2">
          {design.cover_asset_id && <div className="storefront-cover-frame">
            <StudioAssetImage key={design.cover_asset_id} id={design.cover_asset_id} alt="门店封面" />
          </div>}
          <StudioFileInput label="门店封面" onFiles={files => upload(files, ids => edit({ cover_asset_id: ids[0] }))} />
          {design.cover_asset_id && <Button type="button" size="sm" variant="plain"
            onClick={() => edit({ cover_asset_id: null })}>移除封面</Button>}
        </div>}
        {design.modules.includes('featured') && <div className="space-y-2">
          <div className="studio-field-action">
            <Select label="选择重点推荐项目" value={featured} onChange={event => setFeatured(event.target.value)}>
              <option value="">选择已公开项目</option>
              {availableProjects.map(({ project }) => <option key={project.id} value={project.id}>{project.name}</option>)}
            </Select>
            <Button type="button" variant="tinted" disabled={!availableProjects.some(entry => entry.project.id === featured)
              || design.featured_project_ids.length >= 8} onClick={() => {
              edit({ featured_project_ids: [...design.featured_project_ids, featured] })
              setFeatured('')
            }}>添加推荐</Button>
          </div>
          <ol aria-label="重点推荐顺序">
            {design.featured_project_ids.map((id, index) => <li key={id} className="storefront-sort-row">
              <span>{liveNames.get(id) ?? '项目已下架，请移除或重新发布'}</span>
              <div className="flex gap-1">
                <Button type="button" variant="plain" size="sm" disabled={index === 0}
                  onClick={() => edit({ featured_project_ids: moved(design.featured_project_ids, index, index - 1) })}>前移</Button>
                <Button type="button" variant="plain" size="sm" disabled={index === design.featured_project_ids.length - 1}
                  onClick={() => edit({ featured_project_ids: moved(design.featured_project_ids, index, index + 1) })}>后移</Button>
                <Button type="button" variant="plain" size="sm"
                  onClick={() => edit({ featured_project_ids: design.featured_project_ids.filter(item => item !== id) })}>移除</Button>
              </div>
            </li>)}
          </ol>
        </div>}
        {design.modules.includes('gallery') && <div className="space-y-2">
          <StudioFileInput label="上传主题样片" multiple disabled={design.gallery_asset_ids.length >= 8}
            onFiles={files => upload(files.slice(0, 8 - design.gallery_asset_ids.length),
              ids => edit({ gallery_asset_ids: [...design.gallery_asset_ids, ...ids] }))} />
          <Button type="button" size="sm" variant="tinted" aria-expanded={showLibrary}
            onClick={() => setShowLibrary(value => !value)}>从本店素材选取</Button>
          {showLibrary && <>
            {library.length === 0 ? <p className="text-body-sm text-label-muted">暂无可添加的图片。</p>
              : <div className="storefront-media-grid" aria-label="本店素材">
                {library.slice(0, libraryLimit).map((id, index) => <button type="button" key={id}
                  aria-label={'选择素材 ' + (index + 1)} aria-pressed={asset === id}
                  className="storefront-media-frame studio-asset-choice" onClick={() => setAsset(id)}>
                  <StudioAssetImage id={id} alt="" lazy />
                </button>)}
              </div>}
            <div className="flex flex-wrap gap-2">
              <Button type="button" size="sm" disabled={!library.includes(asset) || design.gallery_asset_ids.length >= 8}
                onClick={() => { edit({ gallery_asset_ids: [...design.gallery_asset_ids, asset] }); setAsset('') }}>添加选中图片</Button>
              {library.length > libraryLimit && <Button type="button" size="sm" variant="plain"
                onClick={() => setLibraryLimit(value => value + 12)}>显示更多素材</Button>}
            </div>
          </>}
          <ol className="storefront-media-grid" aria-label="主题样片顺序">
            {design.gallery_asset_ids.map((id, index) => <li key={id}>
              <div className="storefront-media-frame"><StudioAssetImage id={id} alt={'主题样片 ' + (index + 1)} /></div>
              <div className="storefront-media-controls">
                <Button type="button" variant="plain" size="sm" disabled={index === 0} aria-label={'前移主题样片 ' + (index + 1)}
                  onClick={() => edit({ gallery_asset_ids: moved(design.gallery_asset_ids, index, index - 1) })}>前移</Button>
                <Button type="button" variant="plain" size="sm" disabled={index === design.gallery_asset_ids.length - 1}
                  aria-label={'后移主题样片 ' + (index + 1)}
                  onClick={() => edit({ gallery_asset_ids: moved(design.gallery_asset_ids, index, index + 1) })}>后移</Button>
                <Button type="button" variant="plain" size="sm" aria-label={'移除主题样片 ' + (index + 1)}
                  onClick={() => edit({ gallery_asset_ids: design.gallery_asset_ids.filter(item => item !== id) })}>移除</Button>
              </div>
            </li>)}
          </ol>
        </div>}
        {design.modules.includes('notice') && <Textarea label="门店须知" rows={4} maxLength={2000} value={design.notice}
          placeholder="填写到店准备、预约改期或拍摄注意事项" onChange={event => edit({ notice: event.target.value })} />}
      </div>
    </div>
    <div className="studio-scope-actions">
      <Button type="button" variant="gray" disabled={!dirty} onClick={() => onSave(false)}>保存装修草稿</Button>
      <Button type="button" onClick={() => onSave(true)}>发布门店装修</Button>
    </div>
  </section>
}
