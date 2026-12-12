import { useState } from 'react'
import { Button, Input, Select } from '@/components/ui'
import type { StudioCategoryPlacement, StudioProjectDraft } from '@/api/studioStorefront'
import { MAX_STUDIO_CATEGORIES, categoryOrder, moved, newEntryId } from './studioWorkbench'

export function StudioCategoryEditor({ placements, projects, onChange, dirty, onSave }: {
  placements: StudioCategoryPlacement[]
  projects: Map<string, StudioProjectDraft>
  onChange: (placements: StudioCategoryPlacement[]) => void
  dirty: boolean
  onSave: (publish: boolean) => void
}) {
  const [selection, setSelection] = useState('')
  const ordered = categoryOrder(placements)
  const category = ordered.find(item => item.id === selection) ?? ordered[0]
  const hasChildren = placements.some(item => item.parent_id === category?.id)
  const siblings = placements.filter(item => item.parent_id === category?.parent_id)
  const siblingIndex = siblings.indexOf(category)

  function add(parentId: string | null) {
    if (placements.length >= MAX_STUDIO_CATEGORIES) return
    const id = newEntryId()
    onChange([...placements, { id, name: '', parent_id: parentId, project_ids: [] }])
    setSelection(id)
  }

  function edit(patch: Partial<StudioCategoryPlacement>) {
    onChange(placements.map(item => item.id === category.id ? { ...item, ...patch } : item))
  }

  function moveCategory(offset: number) {
    const neighbor = siblings[siblingIndex + offset]
    onChange(moved(placements, placements.indexOf(category), placements.indexOf(neighbor)))
  }

  return <section className="storefront-panel" aria-label="分类与陈列">
    <div className="studio-section-header">
      <div>
        <h2 className="text-heading-md font-semibold">分类与陈列</h2>
        <p className="text-body-sm text-label-muted">管理拍摄分类和类目内的陈列顺序。项目归属在项目编辑中调整。</p>
      </div>
      <Button variant="tinted" type="button" disabled={placements.length >= MAX_STUDIO_CATEGORIES} onClick={() => add(null)}>新增一级分类</Button>
    </div>
    {category && <div className="storefront-editor-grid">
      <div className="space-y-1 studio-category-scroller" aria-label="拍摄分类列表">
        {ordered.map(item => <button type="button" key={item.id} className={'storefront-side-button' + (item.parent_id ? ' studio-nested-category' : '')}
          aria-pressed={category.id === item.id} onClick={() => setSelection(item.id)}>
          <span>{item.name || '未命名分类'}</span><span className="text-caption text-label-muted">{item.project_ids.length} 项</span>
        </button>)}
      </div>
      <div className="min-w-0 space-y-4">
        <div className="storefront-input-grid">
          <Input label="分类名称" maxLength={50} value={category.name} onChange={event => edit({ name: event.target.value })} />
          <Select label="上级分类" value={category.parent_id ?? ''} disabled={hasChildren}
            onChange={event => edit({ parent_id: event.target.value || null })}>
            <option value="">一级分类</option>
            {placements.filter(item => !item.parent_id && item.id !== category.id).map(item =>
              <option key={item.id} value={item.id}>{item.name || '未命名分类'}</option>)}
          </Select>
        </div>
        <div className="flex flex-wrap gap-2">
          {!category.parent_id && <Button type="button" size="sm" variant="tinted" disabled={placements.length >= MAX_STUDIO_CATEGORIES}
            onClick={() => add(category.id)}>添加二级分类</Button>}
          <Button type="button" size="sm" variant="plain" disabled={siblingIndex <= 0} onClick={() => moveCategory(-1)}>前移分类</Button>
          <Button type="button" size="sm" variant="plain" disabled={siblingIndex >= siblings.length - 1} onClick={() => moveCategory(1)}>后移分类</Button>
          <Button type="button" size="sm" variant="plain" disabled={hasChildren || !!category.project_ids.length}
            onClick={() => onChange(placements.filter(item => item.id !== category.id))}>移除空分类</Button>
        </div>
        {category.project_ids.length > 0 && <div>
          <h3 className="text-form-label font-medium">项目展示顺序</h3>
          <ol aria-label="项目展示顺序">
            {category.project_ids.map((id, index) => <li key={id} className="storefront-sort-row">
              <span>{projects.get(id)?.name || '未命名项目'}</span>
              <div className="flex gap-1">
                <Button type="button" size="sm" variant="plain" disabled={index === 0}
                  aria-label={'前移' + (projects.get(id)?.name || '项目')}
                  onClick={() => edit({ project_ids: moved(category.project_ids, index, index - 1) })}>前移</Button>
                <Button type="button" size="sm" variant="plain" disabled={index === category.project_ids.length - 1}
                  aria-label={'后移' + (projects.get(id)?.name || '项目')}
                  onClick={() => edit({ project_ids: moved(category.project_ids, index, index + 1) })}>后移</Button>
              </div>
            </li>)}
          </ol>
        </div>}
      </div>
    </div>}
    <div className="studio-scope-actions">
      <Button type="button" variant="gray" disabled={!dirty} onClick={() => onSave(false)}>保存分类草稿</Button>
      <Button type="button" onClick={() => onSave(true)}>发布分类与陈列</Button>
    </div>
  </section>
}
