import client from './client'

export interface ShootingPlan {
  quote_mode: 'consultation' | 'fixed' | 'starting_at'
  price_fen: number | null
  format: string
  duration_minutes: number | null
  participants: string
  makeup: string
  wardrobe: string
  retouched_count: number | null
  delivery_days: number | null
}

export interface BookedProject {
  id: string
  name: string
  category: string
  introduction: string
  shooting_guide: string
  delivery_notes: string
  plan: ShootingPlan | null
}

export interface StudioProjectDraft {
  id: string
  name: string
  introduction: string
  shooting_guide: string
  delivery_notes?: string
  sample_asset_ids: string[]
  listed: boolean
  plan?: ShootingPlan | null
  retired?: 'withdrawn' | 'archived' | null
}

export interface StudioCategoryDraft {
  id: string
  name: string
  parent_id?: string | null
  projects: StudioProjectDraft[]
}

export type StudioModule = 'introduction' | 'cover' | 'featured' | 'catalog' | 'gallery' | 'notice'

export interface StudioDesign {
  introduction: string
  address: string
  cover_asset_id: string | null
  modules: StudioModule[]
  featured_project_ids: string[]
  gallery_asset_ids: string[]
  notice: string
}

export interface StudioCatalogDraft extends Omit<StudioDesign, 'modules' | 'featured_project_ids' | 'gallery_asset_ids' | 'notice'> {
  modules?: StudioModule[]
  featured_project_ids?: string[]
  gallery_asset_ids?: string[]
  notice?: string
  categories: StudioCategoryDraft[]
}

export interface StudioCategoryPlacement {
  id: string
  name: string
  parent_id: string | null
  project_ids: string[]
}

export interface StudioProjectEdit {
  categoryId: string
  project: StudioProjectDraft
}

export type ProjectAvailabilityAction = 'pause' | 'resume' | 'withdraw' | 'archive' | 'restore'

interface StudioActivity {
  revision: number
  actor_id: number
  action: string
  label: string
  created_at: string
}

export interface StudioStorefrontWorkspace {
  revision: number
  draft: StudioCatalogDraft
  published: StudioCatalogDraft | null
  asset_ids: string[]
  activity?: StudioActivity[]
}

const endpoint = '/api/v1/company/storefront'

export async function getStudioStorefront(signal?: AbortSignal) {
  const { data } = await client.get<StudioStorefrontWorkspace>(endpoint, { signal })
  return data
}

export async function saveStudioProject(edit: StudioProjectEdit, revision: number, publish: boolean) {
  const { data } = await client.put<StudioStorefrontWorkspace>(endpoint + '/projects/' + edit.project.id, {
    category_id: edit.categoryId, project: edit.project, expected_revision: revision, publish,
  })
  return data
}

export async function changeStudioProjectAvailability(projectId: string, action: ProjectAvailabilityAction, revision: number) {
  const { data } = await client.patch<StudioStorefrontWorkspace>(endpoint + '/projects/' + projectId + '/availability', {
    action, expected_revision: revision,
  })
  return data
}

export async function saveStudioCategories(categories: StudioCategoryPlacement[], revision: number, publish: boolean) {
  const { data } = await client.put<StudioStorefrontWorkspace>(endpoint + '/categories', {
    categories, expected_revision: revision, publish,
  })
  return data
}

export async function saveStudioDesign(design: StudioDesign, revision: number, publish: boolean) {
  const { data } = await client.put<StudioStorefrontWorkspace>(endpoint + '/design', {
    design, expected_revision: revision, publish,
  })
  return data
}

export async function uploadStudioAsset(file: File) {
  const form = new FormData()
  form.append('file', file)
  const { data } = await client.post<{ id: string }>(endpoint + '/assets', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data.id
}

export async function getStudioAsset(id: string, signal?: AbortSignal) {
  const { data } = await client.get<Blob>(endpoint + '/assets/' + id, { responseType: 'blob', signal })
  return data
}

export async function deleteStudioAsset(id: string) {
  await client.delete(endpoint + '/assets/' + id)
}
