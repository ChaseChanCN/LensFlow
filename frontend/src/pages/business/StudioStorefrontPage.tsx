import { useRef, useState } from 'react'
import { useQuery, useQueryClient, type QueryKey } from '@tanstack/react-query'
import { isAxiosError } from 'axios'
import { Layout } from '@/components/Layout'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { UnsavedChangesGuard } from '@/components/photo-editor/UnsavedChangesGuard'
import { WorkspaceHeader } from '@/components/workspace/WorkspaceHeader'
import { Button, ErrorState, LoadingState, Modal } from '@/components/ui'
import { extractErrorMessage } from '@/api/auth'
import {
  changeStudioProjectAvailability, deleteStudioAsset, getStudioStorefront,
  saveStudioCategories, saveStudioDesign, saveStudioProject, uploadStudioAsset,
  type ProjectAvailabilityAction, type StudioCatalogDraft, type StudioProjectEdit, type StudioStorefrontWorkspace,
} from '@/api/studioStorefront'
import { StudioAssetImage, StudioCatalogEditor, type AttachStudioFiles } from './StudioCatalogEditor'
import { StudioCategoryEditor } from './StudioCategoryEditor'
import { StudioDesignEditor } from './StudioDesignEditor'
import { StudioStorefrontPreview } from './StudioStorefrontPreview'
import { categoryPlacements, moduleLabels, projectEntries, rebasePlacements, same, storefrontDesign } from './studioWorkbench'
import './studio-storefront.css'

const views = { projects: '拍摄项目', categories: '分类与陈列', design: '门店装修' }
type View = keyof typeof views

const activityLabels: Record<string, string> = {
  publish_storefront: '发布门店',
  publish_project: '发布项目', pause_project: '暂停预约', resume_project: '恢复预约',
  withdraw_project: '下架项目', archive_project: '归档项目', restore_project: '恢复草稿',
  publish_categories: '发布分类与陈列', publish_design: '发布门店装修',
}

function usedAssets(catalog: StudioCatalogDraft | null): string[] {
  if (!catalog) return []
  return [
    ...(catalog.cover_asset_id ? [catalog.cover_asset_id] : []),
    ...(catalog.gallery_asset_ids ?? []),
    ...projectEntries(catalog).flatMap(({ project }) => project.sample_asset_ids),
  ]
}

function storefrontError(error: unknown) {
  if (isAxiosError(error)) {
    const detail: unknown = error.response?.data?.detail
    if (typeof detail === 'string' && detail.trim()) return detail
    if (error.response?.status === 422 && Array.isArray(detail)) return '请检查项目、分类或装修内容的格式。'
  }
  return error instanceof Error && !isAxiosError(error) ? error.message : extractErrorMessage(error)
}

export function StudioStorefrontPage() {
  const { data: session } = useBusinessSession()
  const company = session?.company
  const key = ['studio-storefront', session?.user.id, company?.id]
  const query = useQuery({
    queryKey: key, queryFn: ({ signal }) => getStudioStorefront(signal),
    enabled: !!company?.id, retry: false, refetchOnWindowFocus: false, refetchOnReconnect: false,
  })
  return <Layout>
    {query.isPending ? <LoadingState label="正在读取门店" />
      : query.isError || !company ? <ErrorState title="门店读取失败" onRetry={() => { void query.refetch() }} />
        : <StorefrontEditor key={key.join(':')} initial={query.data} queryKey={key}
          companyName={company.name} companyIntro={company.description} companyPhone={company.contact_phone} />}
  </Layout>
}

function StorefrontEditor({ initial, queryKey, companyName, companyIntro, companyPhone }: {
  initial: StudioStorefrontWorkspace
  queryKey: QueryKey
  companyName: string
  companyIntro?: string | null
  companyPhone?: string | null
}) {
  const queryClient = useQueryClient()
  const [workspace, setWorkspace] = useState(initial)
  const [edits, setEdits] = useState<Record<string, StudioProjectEdit>>({})
  const [placements, setPlacements] = useState(() => categoryPlacements(initial.draft))
  const [design, setDesign] = useState(() => storefrontDesign(initial.draft))
  const [view, setView] = useState<View>('projects')
  const [busy, setBusy] = useState('')
  const locked = useRef(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [preview, setPreview] = useState<'public' | 'design' | null>(null)
  const [publish, setPublish] = useState<'categories' | 'design' | null>(null)
  const [reload, setReload] = useState(false)
  const [showUnused, setShowUnused] = useState(false)
  const [visibleAssets, setVisibleAssets] = useState(12)
  const categoriesDirty = !same(placements, categoryPlacements(workspace.draft))
  const designDirty = !same(design, storefrontDesign(workspace.draft))
  const dirty = categoriesDirty || designDirty || Object.keys(edits).length > 0
  const used = new Set([
    ...usedAssets(workspace.draft), ...usedAssets(workspace.published),
    ...usedAssets({ ...design, categories: [] }),
    ...Object.values(edits).flatMap(({ project }) => project.sample_asset_ids),
  ])
  const unused = workspace.asset_ids.filter(id => !used.has(id))

  async function run(action: string, execute: () => Promise<void>) {
    if (locked.current) return false
    locked.current = true
    setBusy(action)
    setError('')
    setNotice('')
    try {
      await execute()
      return true
    } catch (caught) {
      setError(storefrontError(caught))
      return false
    } finally {
      locked.current = false
      setBusy('')
    }
  }

  function applyWorkspace(fresh: StudioStorefrontWorkspace, scope?: View | 'reload') {
    const saved = categoryPlacements(fresh.draft)
    setPlacements(current => scope === 'categories' || scope === 'reload'
      ? saved : rebasePlacements(current, categoryPlacements(workspace.draft), saved))
    if (scope === 'design' || scope === 'reload') setDesign(storefrontDesign(fresh.draft))
    if (scope === 'reload') setEdits({})
    setWorkspace(fresh)
    queryClient.setQueryData(queryKey, fresh)
  }

  function discard(id: string) {
    setEdits(current => {
      const next = { ...current }
      delete next[id]
      return next
    })
  }

  function saveProject(edit: StudioProjectEdit, publishProject: boolean) {
    return run('project', async () => {
      const fresh = await saveStudioProject(edit, workspace.revision, publishProject)
      applyWorkspace(fresh, 'projects')
      discard(edit.project.id)
      setNotice(publishProject ? '已发布该项目。' : '项目草稿已保存。')
    })
  }

  function changeAvailability(projectId: string, action: ProjectAvailabilityAction) {
    void run('availability', async () => {
      const fresh = await changeStudioProjectAvailability(projectId, action, workspace.revision)
      const saved = projectEntries(fresh.draft).find(entry => entry.project.id === projectId)?.project
      applyWorkspace(fresh, 'projects')
      if (saved) setEdits(current => {
        const edit = current[projectId]
        return edit ? { ...current, [projectId]: {
          ...edit, project: { ...edit.project, listed: saved.listed, retired: saved.retired },
        } } : current
      })
      const notices = {
        pause: '已暂停该项目的预约，顾客仍可浏览样片。',
        resume: '已恢复该项目预约。',
        withdraw: '已从门店下架该项目。',
        archive: '项目已归档。',
        restore: '项目已恢复为草稿。',
      }
      setNotice(notices[action])
    })
  }

  function saveScope(scope: 'categories' | 'design', publishScope: boolean) {
    if (publishScope) setPublish(null)
    void run(scope, async () => {
      const fresh = scope === 'categories'
        ? await saveStudioCategories(placements, workspace.revision, publishScope)
        : await saveStudioDesign(design, workspace.revision, publishScope)
      applyWorkspace(fresh, scope)
      setNotice(publishScope ? '已发布' + views[scope] + '。' : views[scope] + '草稿已保存。')
    })
  }

  const upload: AttachStudioFiles = (files, attach) => {
    void run('upload', async () => {
      if (files.some(file => !file.size || file.size > 10 * 1024 * 1024)) throw new Error('请选择 10 MB 以内的图片。')
      const added: string[] = []
      try {
        for (const file of files) added.push(await uploadStudioAsset(file))
      } finally {
        if (added.length) {
          setWorkspace(current => ({ ...current, asset_ids: [...current.asset_ids, ...added] }))
          attach(added)
        }
      }
      setNotice('图片已上传。')
    })
  }

  function readLatest() {
    setReload(false)
    void run('reload', async () => {
      applyWorkspace(await getStudioStorefront(), 'reload')
      setNotice('已载入最新内容。')
    })
  }

  function selectView(next: View) {
    setView(next)
    setError('')
    setNotice('')
  }

  const opened = projectEntries(workspace.published)
  const savedProjects = new Map(projectEntries(workspace.draft).map(({ project }) => [project.id, project]))
  return <div className="storefront-workspace workspace-redesign-page space-y-4">
    <UnsavedChangesGuard dirty={dirty || busy === 'upload'} />
    <WorkspaceHeader title="门店管理" description={companyName} actions={
      <Button type="button" variant="tinted" disabled={!!busy || !workspace.published} onClick={() => setPreview('public')}>预览已发布门店</Button>
    } />
    <div className="storefront-publishbar">
      <nav className="studio-view-tabs" aria-label="门店管理视图">
        {(Object.keys(views) as View[]).map(key => <Button key={key} type="button"
          aria-pressed={view === key} variant={view === key ? 'tinted' : 'plain'} disabled={!!busy}
          onClick={() => selectView(key)}>{views[key]}</Button>)}
      </nav>
      <Button type="button" size="sm" variant="plain" disabled={!!busy} loading={busy === 'reload'}
        onClick={() => dirty ? setReload(true) : readLatest()}>重新载入</Button>
    </div>
    {error && <p role="alert" className="rounded-control bg-error-bg px-4 py-3 text-error-label">{error}</p>}
    {notice && <p role="status" className="text-body-sm text-label">{notice}</p>}
    {busy === 'upload' && <p role="status" className="text-body-sm text-label-muted">正在上传图片</p>}
    <fieldset className="min-w-0 space-y-4" disabled={!!busy} aria-label="门店编辑">
      {view === 'projects' && <StudioCatalogEditor catalog={workspace.draft} published={workspace.published}
        edits={edits} onEdit={edit => setEdits(current => ({ ...current, [edit.project.id]: edit }))}
        onDiscard={discard} onSave={saveProject} onAvailability={changeAvailability} upload={upload}
        openCategories={() => selectView('categories')} busy={!!busy} error={error} />}
      {view === 'categories' && <StudioCategoryEditor placements={placements} projects={savedProjects}
        onChange={setPlacements} dirty={categoriesDirty} onSave={apply => apply ? setPublish('categories') : saveScope('categories', false)} />}
      {view === 'design' && <StudioDesignEditor design={design} onChange={setDesign} upload={upload}
        assetIds={workspace.asset_ids} liveProjects={opened} phone={companyPhone} dirty={designDirty}
        onPreview={() => setPreview('design')} onSave={apply => apply ? setPublish('design') : saveScope('design', false)} />}
      {view === 'design' && unused.length > 0 && <section aria-label="未使用图片" className="storefront-panel">
        <Button type="button" variant="plain" aria-expanded={showUnused} onClick={() => setShowUnused(value => !value)}>
          {showUnused ? '收起' : '查看'}未使用图片（{unused.length}）
        </Button>
        {showUnused && <>
          <ul className="storefront-media-grid">
            {unused.slice(0, visibleAssets).map((id, index) => <li key={id} className="storefront-media-tile">
              <div className="storefront-media-frame"><StudioAssetImage id={id} alt={'未使用图片 ' + (index + 1)} /></div>
              <Button type="button" size="sm" variant="plain" aria-label={'删除未使用图片 ' + (index + 1)}
                onClick={() => { void run('delete', async () => {
                  await deleteStudioAsset(id)
                  setWorkspace(current => ({ ...current, asset_ids: current.asset_ids.filter(asset => asset !== id) }))
                  setNotice('已删除未使用的图片。')
                }) }}>删除图片</Button>
            </li>)}
          </ul>
          {unused.length > visibleAssets && <Button type="button" size="sm" variant="tinted"
            onClick={() => setVisibleAssets(count => count + 12)}>载入更多图片</Button>}
        </>}
      </section>}
    </fieldset>
    {workspace.activity && workspace.activity.length > 0 && <details className="storefront-panel studio-activity">
      <summary>操作记录</summary>
      <ol>
        {workspace.activity.map(item => <li key={item.revision} className="storefront-sort-row">
          <span>{activityLabels[item.action] ?? item.action} · {item.label}</span>
          <span className="text-caption text-label-muted">{new Date(item.created_at).toLocaleString('zh-CN')} · 账号 {item.actor_id}</span>
        </li>)}
      </ol>
    </details>}
    {preview && <StudioStorefrontPreview
      design={preview === 'design' ? design : storefrontDesign(workspace.published ?? workspace.draft)}
      categories={workspace.published?.categories ?? []} companyName={companyName} companyIntro={companyIntro}
      phone={companyPhone} title={preview === 'design' ? '装修草稿预览' : '已发布门店预览'} close={() => setPreview(null)} />}
    {publish && <Modal isOpen title={'发布' + views[publish]} size="sm" onClose={() => setPublish(null)}
      footer={<><Button type="button" variant="plain" onClick={() => setPublish(null)}>返回编辑</Button>
        <Button type="button" onClick={() => saveScope(publish, true)}>确认发布</Button></>}>
      {publish === 'design'
        ? <p>本次将发布门店资料与展示模块。{design.modules.map(module => moduleLabels[module]).join('、')}</p>
        : <p>本次将发布公开项目的分类名称、分组和排列顺序。{placements.map(category => category.name).filter(Boolean).join('、')}</p>}
    </Modal>}
    <Modal isOpen={reload} title="重新载入门店" size="sm" onClose={() => setReload(false)}
      footer={<><Button type="button" variant="gray" onClick={() => setReload(false)}>继续编辑</Button>
        <Button type="button" onClick={readLatest}>放弃未保存修改并载入</Button></>}>
      <p>重新载入会替换当前表单中的未保存修改。</p>
    </Modal>
  </div>
}
