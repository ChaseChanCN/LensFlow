import type {
  StudioCatalogDraft, StudioCategoryPlacement, StudioDesign, StudioModule, StudioProjectDraft, StudioProjectEdit,
} from '@/api/studioStorefront'

export const MAX_STUDIO_CATEGORIES = 64
export const MAX_STUDIO_PROJECTS = 64

export const moduleLabels: Record<StudioModule, string> = {
  introduction: '门店介绍', cover: '门店封面', featured: '重点推荐',
  catalog: '分类目录', gallery: '主题样片', notice: '门店须知',
}

export function storefrontDesign(catalog: StudioCatalogDraft): StudioDesign {
  return {
    introduction: catalog.introduction, address: catalog.address, cover_asset_id: catalog.cover_asset_id,
    modules: catalog.modules ?? ['introduction', 'cover', 'catalog'],
    featured_project_ids: catalog.featured_project_ids ?? [],
    gallery_asset_ids: catalog.gallery_asset_ids ?? [], notice: catalog.notice ?? '',
  }
}

export function categoryPlacements(catalog: StudioCatalogDraft): StudioCategoryPlacement[] {
  return catalog.categories.map(category => ({
    id: category.id, name: category.name, parent_id: category.parent_id ?? null,
    project_ids: category.projects.map(project => project.id),
  }))
}

export function rebasePlacements(
  local: StudioCategoryPlacement[], before: StudioCategoryPlacement[], after: StudioCategoryPlacement[],
) {
  if (same(local, before)) return after
  const known = new Map(after.map(category => [category.id, category]))
  const rebased = local.map(category => {
    const saved = known.get(category.id)
    known.delete(category.id)
    if (!saved) return category
    return {
      ...category,
      project_ids: [
        ...category.project_ids.filter(id => saved.project_ids.includes(id)),
        ...saved.project_ids.filter(id => !category.project_ids.includes(id)),
      ],
    }
  })
  return [...rebased, ...Array.from(known.values()).filter(category => category.project_ids.length)]
}

export function same(a: unknown, b: unknown) {
  return JSON.stringify(a) === JSON.stringify(b)
}

export function newEntryId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, '0')).join('')
}

export function moved<T>(items: T[], index: number, to: number): T[] {
  const reordered = items.slice()
  const [item] = reordered.splice(index, 1)
  reordered.splice(to, 0, item)
  return reordered
}

export function categoryOrder<T extends { id: string; parent_id?: string | null }>(items: T[]) {
  return items.filter(item => !item.parent_id).flatMap(parent => [
    parent, ...items.filter(item => item.parent_id === parent.id),
  ])
}

export function projectEntries(catalog?: StudioCatalogDraft | null): StudioProjectEdit[] {
  return catalog?.categories.flatMap(category => category.projects.map(project => ({ categoryId: category.id, project }))) ?? []
}

export function projectContent(project: StudioProjectDraft) {
  return {
    name: project.name, introduction: project.introduction, shooting_guide: project.shooting_guide,
    delivery_notes: project.delivery_notes ?? '', sample_asset_ids: project.sample_asset_ids,
    plan: project.plan ?? null,
  }
}
