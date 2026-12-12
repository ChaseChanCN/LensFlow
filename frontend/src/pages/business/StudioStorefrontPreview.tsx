import { useState } from 'react'
import { Button, Modal } from '@/components/ui'
import type { StudioCategoryDraft, StudioDesign, StudioModule, StudioProjectDraft } from '@/api/studioStorefront'
import { StudioAssetImage, StudioProjectPreview } from './StudioCatalogEditor'
import { categoryOrder } from './studioWorkbench'

function ProjectCards({ projects, onOpen, fitSingle = false }: {
  projects: StudioProjectDraft[]
  onOpen: (project: StudioProjectDraft) => void
  fitSingle?: boolean
}) {
  return <div className={'storefront-preview-cards' + (fitSingle && projects.length === 1 ? ' is-single' : '')}>
    {projects.map(project => <button key={project.id} type="button"
      className="storefront-preview-card" onClick={() => onOpen(project)}>
      <span className="storefront-media-frame">
        {project.sample_asset_ids[0] && <StudioAssetImage id={project.sample_asset_ids[0]} alt="" />}
      </span>
      <span>{project.name}{!project.listed && <small className="block text-label-muted">暂停预约</small>}</span>
    </button>)}
  </div>
}

export function StudioStorefrontPreview({ design, categories, companyName, companyIntro, phone, title, close }: {
  design: StudioDesign
  categories: StudioCategoryDraft[]
  companyName: string
  companyIntro?: string | null
  phone?: string | null
  title: string
  close: () => void
}) {
  const [categoryId, setCategoryId] = useState('')
  const [expanded, setExpanded] = useState<string | null>(null)
  const [project, setProject] = useState<StudioProjectDraft>()
  const ordered = categoryOrder(categories)
  const category = ordered.find(item => item.id === categoryId) ?? ordered.find(item => item.projects.length > 0)
  const expandedId = expanded ?? category?.parent_id ?? category?.id
  const parents = new Set(ordered.flatMap(item => item.parent_id ? [item.parent_id] : []))
  const visibleCategories = ordered.filter(item => !item.parent_id || item.parent_id === expandedId)
  const featured = design.featured_project_ids
    .flatMap(id => categories.flatMap(item => item.projects.filter(project => project.id === id)))

  function selectCategory(item: StudioCategoryDraft) {
    if (parents.has(item.id) && expandedId === item.id) {
      setExpanded('')
      return
    }
    const next = item.projects.length ? item : ordered.find(child => child.parent_id === item.id)
    if (next) setCategoryId(next.id)
    setExpanded(item.parent_id || item.id)
  }

  const modules: Record<StudioModule, React.ReactNode> = {
    introduction: <div className="space-y-2">
      <p className="storefront-preview-text">{design.introduction || companyIntro}</p>
      {design.address && <p className="text-body-sm text-label-muted">{design.address}</p>}
      {phone && <p className="text-body-sm text-label-muted">公开联系电话 {phone}</p>}
    </div>,
    cover: design.cover_asset_id && <div className="storefront-cover-frame">
      <StudioAssetImage id={design.cover_asset_id} alt="门店封面" />
    </div>,
    featured: featured.length > 0 && <section className="space-y-2">
      <h4 className="font-semibold">重点推荐</h4><ProjectCards projects={featured} onOpen={setProject} />
    </section>,
    catalog: <section className="space-y-2">
      <h4 className="font-semibold">拍摄项目</h4>
      {category ? <div className="storefront-preview-grid">
        <div className="space-y-1 studio-category-scroller">
          {visibleCategories.map(item => <button type="button" key={item.id}
            className={'storefront-side-button' + (item.parent_id ? ' studio-nested-category' : '')}
            aria-pressed={category.id === item.id} aria-expanded={parents.has(item.id) ? expandedId === item.id : undefined}
            onClick={() => selectCategory(item)}>
            <span>{item.name}</span>
            {parents.has(item.id) && <span aria-hidden="true">{expandedId === item.id ? '⌃' : '⌄'}</span>}
          </button>)}
        </div>
        <div className="min-w-0 space-y-2">
          <h5 className="font-medium">{category.name}</h5>
          <ProjectCards projects={category.projects} onOpen={setProject} fitSingle />
        </div>
      </div> : <p className="text-body-sm text-label-muted">暂无已发布的拍摄项目。</p>}
    </section>,
    gallery: design.gallery_asset_ids.length > 0 && <section className="space-y-2">
      <h4 className="font-semibold">主题样片</h4>
      <div className="storefront-preview-cards">
        {design.gallery_asset_ids.map((id, index) => <div className="storefront-media-frame" key={id}>
          <StudioAssetImage id={id} alt={'主题样片 ' + (index + 1)} />
        </div>)}
      </div>
    </section>,
    notice: design.notice && <section className="space-y-2">
      <h4 className="font-semibold">门店须知</h4><p className="storefront-preview-text">{design.notice}</p>
    </section>,
  }

  return <Modal isOpen title={title} size="lg" onClose={close}>
    <div className="storefront-preview">
      {project ? <>
        <Button type="button" size="sm" variant="plain" onClick={() => setProject(undefined)}>返回门店预览</Button>
        <StudioProjectPreview project={project} categoryName={
          categories.find(item => item.projects.some(entry => entry.id === project.id))?.name ?? ''
        } />
      </> : <>
        <h3 className="text-heading-lg font-semibold">{companyName}</h3>
        {design.modules.map(module => modules[module] && <div key={module}>{modules[module]}</div>)}
      </>}
    </div>
  </Modal>
}
