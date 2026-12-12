import type { ReactNode } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { beforeEach, expect, it, vi } from 'vitest'
import {
  changeStudioProjectAvailability, getStudioStorefront, saveStudioDesign, saveStudioProject, type StudioStorefrontWorkspace,
} from '@/api/studioStorefront'
import { StudioStorefrontPage } from './StudioStorefrontPage'

vi.mock('@/components/Layout', () => ({ Layout: ({ children }: { children: ReactNode }) => <main>{children}</main> }))
vi.mock('@/components/business/useBusinessSession', () => ({
  useBusinessSession: () => ({ data: { user: { id: 3 }, company: { id: 5, name: '摄影工作室' } } }),
}))
vi.mock('@/api/studioStorefront', () => ({
  getStudioStorefront: vi.fn(),
  changeStudioProjectAvailability: vi.fn(),
  saveStudioCategories: vi.fn(),
  saveStudioDesign: vi.fn(),
  saveStudioProject: vi.fn(),
  uploadStudioAsset: vi.fn(),
  getStudioAsset: vi.fn(async () => new Blob()),
  deleteStudioAsset: vi.fn(),
}))

const portrait = {
  id: '1'.repeat(32), name: '窗边肖像', introduction: '自然光写真', shooting_guide: '确认风格后拍摄',
  delivery_notes: '', sample_asset_ids: ['6'.repeat(32)], listed: true,
}
const family = { ...portrait, id: '2'.repeat(32), name: '家庭纪实', introduction: '家庭合影' }
const catalog = {
  introduction: '', address: '', cover_asset_id: null, categories: [
    { id: '3'.repeat(32), name: '个人写真', projects: [portrait] },
    { id: '4'.repeat(32), name: '家庭合影', projects: [family] },
  ],
}
const workspace: StudioStorefrontWorkspace = { revision: 5, draft: catalog, published: catalog, asset_ids: [] }

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(getStudioStorefront).mockResolvedValue(workspace)
})

function renderWorkbench() {
  const router = createMemoryRouter([{ path: '/', element: <StudioStorefrontPage /> }])
  render(<QueryClientProvider client={new QueryClient()}><RouterProvider router={router} /></QueryClientProvider>)
}

it('filters the catalog and immediately pauses one project while preserving another local edit', async () => {
  const user = userEvent.setup()
  renderWorkbench()
  const list = await screen.findByRole('list', { name: '拍摄项目列表' })

  const search = screen.getByRole('searchbox', { name: '按项目名称搜索' })
  await user.type(search, '肖像')
  expect(within(list).queryByText(family.name)).not.toBeInTheDocument()
  await user.clear(search)
  await user.selectOptions(screen.getByRole('combobox', { name: '拍摄分类' }), catalog.categories[1].id)
  expect(within(list).queryByText(portrait.name)).not.toBeInTheDocument()
  await user.selectOptions(screen.getByRole('combobox', { name: '拍摄分类' }), '')

  await user.click(screen.getByRole('button', { name: '编辑家庭纪实' }))
  const editor = screen.getByRole('dialog', { name: '编辑拍摄项目' })
  await user.type(within(editor).getByLabelText('交付说明（选填）'), '在线选片后交付六张精修')
  await user.click(within(editor).getByRole('button', { name: '返回门店管理' }))

  const paused = { ...catalog, categories: [
    { ...catalog.categories[0], projects: [{ ...portrait, listed: false }] }, catalog.categories[1],
  ] }
  vi.mocked(changeStudioProjectAvailability).mockResolvedValue({ ...workspace, revision: 6, draft: paused, published: paused })
  await user.click(screen.getByRole('button', { name: '暂停窗边肖像的预约' }))
  await screen.findByText('已暂停该项目的预约，顾客仍可浏览样片。')
  expect(changeStudioProjectAvailability).toHaveBeenCalledWith(portrait.id, 'pause', 5)
  expect(saveStudioProject).not.toHaveBeenCalled()
  await user.selectOptions(screen.getByRole('combobox', { name: '预约状态' }), 'paused')
  expect(within(list).getByText(portrait.name)).toBeInTheDocument()
  expect(within(list).queryByText(family.name)).not.toBeInTheDocument()
  await user.selectOptions(screen.getByRole('combobox', { name: '预约状态' }), 'open')
  await user.click(screen.getByRole('button', { name: '编辑家庭纪实' }))
  expect(screen.getByLabelText('交付说明（选填）')).toHaveValue('在线选片后交付六张精修')
})

it('confirms publication of the selected project and leaves another project and the decoration in draft', async () => {
  const user = userEvent.setup()
  renderWorkbench()
  await user.click(await screen.findByRole('button', { name: '门店装修' }))
  await user.type(screen.getByLabelText('公开介绍'), '装修草稿')
  await user.click(screen.getByRole('button', { name: '拍摄项目' }))
  await user.click(screen.getByRole('button', { name: '编辑家庭纪实' }))
  await user.type(screen.getByLabelText('交付说明（选填）'), '家庭项目草稿')
  await user.click(screen.getByRole('button', { name: '返回门店管理' }))
  await user.click(screen.getByRole('button', { name: '编辑窗边肖像' }))
  await user.click(screen.getByRole('button', { name: '填写预约方案' }))
  await user.selectOptions(screen.getByLabelText('报价方式'), 'starting_at')
  await user.type(screen.getByLabelText('金额（元）'), '299.90')
  await user.click(screen.getByRole('button', { name: '预览与发布' }))
  expect(screen.getByText(/299\.9.*起/)).toBeInTheDocument()
  expect(saveStudioProject).not.toHaveBeenCalled()

  vi.mocked(saveStudioProject).mockResolvedValue({ ...workspace, revision: 6 })
  await user.click(screen.getByRole('button', { name: '确认发布项目' }))
  await screen.findByText('已发布该项目。')
  expect(saveStudioProject).toHaveBeenCalledWith({
    categoryId: catalog.categories[0].id,
    project: expect.objectContaining({ id: portrait.id, plan: expect.objectContaining({ price_fen: 29990 }) }),
  }, 5, true)
  expect(saveStudioDesign).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: '编辑家庭纪实' }))
  expect(screen.getByLabelText('交付说明（选填）')).toHaveValue('家庭项目草稿')
  await user.click(screen.getByRole('button', { name: '返回门店管理' }))
  await user.click(screen.getByRole('button', { name: '门店装修' }))
  expect(screen.getByLabelText('公开介绍')).toHaveValue('装修草稿')
})

it('publishes decoration without including unsaved project content in the request', async () => {
  const user = userEvent.setup()
  renderWorkbench()
  await user.click(await screen.findByRole('button', { name: '编辑窗边肖像' }))
  await user.type(screen.getByLabelText('交付说明（选填）'), '待发布项目内容')
  await user.click(screen.getByRole('button', { name: '返回门店管理' }))
  await user.click(screen.getByRole('button', { name: '门店装修' }))
  await user.click(screen.getByRole('button', { name: '添加门店须知' }))
  await user.type(screen.getByLabelText('门店须知'), '请提前预留十分钟。')
  await user.click(screen.getByRole('button', { name: '预览装修' }))
  const preview = screen.getByRole('dialog', { name: '装修草稿预览' })
  expect(within(preview).getByText('请提前预留十分钟。')).toBeInTheDocument()
  await user.keyboard('{Escape}')
  vi.mocked(saveStudioDesign).mockResolvedValue({ ...workspace, revision: 6 })
  await user.click(screen.getByRole('button', { name: '发布门店装修' }))
  await user.click(screen.getByRole('button', { name: /^确认发布$/ }))
  await screen.findByText('已发布门店装修。')
  expect(saveStudioDesign).toHaveBeenCalledWith({
    introduction: '', address: '', cover_asset_id: null, featured_project_ids: [], gallery_asset_ids: [],
    modules: ['introduction', 'cover', 'catalog', 'notice'], notice: '请提前预留十分钟。',
  }, 5, true)
  expect(saveStudioProject).not.toHaveBeenCalled()
})
