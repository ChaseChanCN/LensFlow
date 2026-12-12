import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { safeBusinessReturn, businessReturnLabel } from '@/utils/businessNavigation'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { listMembers, reviewMember, updateMemberBookability, updateMemberPhotographer, type Membership } from '@/api/business'
import { extractErrorMessage } from '@/api/auth'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { Layout } from '@/components/Layout'
import { WorkspaceHeader } from '@/components/workspace/WorkspaceHeader'
import { Button, EmptyState, ErrorState, LoadingState, Select } from '@/components/ui'
import { Checkbox } from '@/components/controls/Checkbox'

const statuses = { pending: '待审核', active: '已激活', rejected: '已拒绝', disabled: '已停用' }
export function CompanyMembersPage() {
  const [search] = useSearchParams()
  const returnTo = safeBusinessReturn(search.get('returnTo'), '/dashboard')
  const session = useBusinessSession()
  const client = useQueryClient()
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const query = useQuery({ queryKey: ['company-members', session.data?.company?.id], queryFn: listMembers })
  const onSaved = () => {
    setSaved(true)
    void client.invalidateQueries({ queryKey: ['company-members'] })
    void client.invalidateQueries({ queryKey: ['company-photographers'] })
    void client.invalidateQueries({ queryKey: ['business-session'] })
  }
  const mutation = useMutation({ mutationFn: ({ member, status, role, is_bookable }: { member: Membership; status: 'active' | 'rejected' | 'disabled'; role: 'photographer' | 'staff'; is_bookable: boolean }) => reviewMember(member.id, { status, role, is_bookable }), onSuccess: onSaved, onError: caught => setError(extractErrorMessage(caught)) })
  const availability = useMutation({ mutationFn: ({ member, bookable }: { member: Membership; bookable: boolean }) => updateMemberBookability(member.id, bookable), onSuccess: onSaved, onError: caught => setError(extractErrorMessage(caught)) })
  const photographer = useMutation({ mutationFn: ({ member, enabled }: { member: Membership; enabled: boolean }) => updateMemberPhotographer(member.id, enabled), onSuccess: onSaved, onError: caught => setError(extractErrorMessage(caught)) })
  const beginSave = () => { setError(''); setSaved(false) }
  const members = query.data?.toSorted((left, right) => Number(right.status === 'pending') - Number(left.status === 'pending'))
  return <Layout><div className="workspace-redesign-page pro-members">
    <WorkspaceHeader title="成员与摄影师" description={session.data?.company?.name}
      actions={<Link className="workspace-secondary-link" to={returnTo}>{businessReturnLabel(returnTo)}</Link>} />
    {error && <p role="alert" className="text-error-label">{error}</p>}
    {saved && <p role="status" className="text-body-sm text-label-muted">成员设置已保存，可预约摄影师目录已更新。返回预约后请按最新目录选择人员。</p>}
    {query.isPending ? <LoadingState label="正在加载公司成员" /> : query.isError ? <ErrorState title="成员加载失败" onRetry={() => { void query.refetch() }} /> : !members?.length ? <EmptyState title="暂无成员" /> : <ul className="space-y-4">{members.map(member => <MemberRow key={`${member.id}-${member.status}-${member.role}-${member.is_photographer}-${member.is_bookable}`} member={member} self={member.user_id === session.data?.user?.id} busy={mutation.isPending || availability.isPending || photographer.isPending} onSave={(status, role, is_bookable) => { beginSave(); mutation.mutate({ member, status, role, is_bookable }) }} onBookabilitySave={bookable => { beginSave(); availability.mutate({ member, bookable }) }} onPhotographerSave={enabled => { beginSave(); photographer.mutate({ member, enabled }) }} />)}</ul>}
  </div></Layout>
}
function MemberRow({ member, self, busy, onSave, onBookabilitySave, onPhotographerSave }: { member: Membership; self: boolean; busy: boolean; onSave: (status: 'active' | 'rejected' | 'disabled', role: 'photographer' | 'staff', bookable: boolean) => void; onBookabilitySave: (bookable: boolean) => void; onPhotographerSave: (enabled: boolean) => void }) {
  const [role, setRole] = useState<'photographer' | 'staff'>(member.role === 'photographer' ? 'photographer' : 'staff')
  const [bookable, setBookable] = useState(member.is_bookable)
  const [photographer, setPhotographer] = useState(member.is_photographer === true)
  return <li className="space-y-2 rounded-[16px] bg-system-bg p-4 sm:p-6">
    <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="break-all font-medium">{member.name} <span className="text-label-muted">#{member.user_id}</span></h2>
      <span className={member.status === 'pending' ? 'rounded-md bg-warning-bg px-2 py-1 text-caption text-warning-label' : 'text-body-sm text-label-muted'}>{statuses[member.status]}</span></div>
    {member.role === 'company_admin' ? <>
      <p className="text-body-sm text-label-muted">公司管理员</p>
      <div className="flex flex-wrap items-center gap-3"><Checkbox checked={photographer} disabled={busy || !self || member.status !== 'active'} onChange={setPhotographer} label="兼任摄影师" /><Button disabled={busy || !self || member.status !== 'active' || photographer === (member.is_photographer === true)} onClick={() => onPhotographerSave(photographer)}>保存摄影师身份</Button></div>
      <p className="text-body-sm text-label-muted">{self ? '开启后保留公司管理员权限。关闭摄影师身份时会同时关闭客户预约资格。' : '管理员的摄影师身份由本人主动设置。'}</p>
      <div className="flex flex-wrap items-center gap-3"><Checkbox checked={bookable} disabled={busy || member.status !== 'active' || member.is_photographer !== true} onChange={setBookable} label="允许客户预约" /><Button disabled={busy || member.status !== 'active' || member.is_photographer !== true || bookable === member.is_bookable} onClick={() => onBookabilitySave(bookable)}>保存预约设置</Button></div>
      <p className="text-body-sm text-label-muted">只有已开启摄影师身份并开放预约，才会出现在本公司的客户摄影师目录中。</p>
    </> : <>
      <div className="flex flex-wrap items-center gap-4"><Select label={'成员 #' + member.user_id + ' 角色'} value={role} disabled={busy} onChange={event => { const next = event.target.value as 'photographer' | 'staff'; setRole(next); if (next === 'staff') setBookable(false) }}><option value="staff">员工（只读）</option><option value="photographer">摄影师</option></Select><Checkbox checked={bookable} disabled={busy || role !== 'photographer'} onChange={setBookable} label="允许客户预约" /></div>
      <div className="flex flex-wrap gap-2">{['pending', 'active'].includes(member.status) && <Button disabled={busy} onClick={() => onSave('active', role, role === 'photographer' && bookable)}>{member.status === 'active' ? '保存成员设置' : '激活成员'}</Button>}{member.status === 'pending' && <Button variant="gray" disabled={busy} onClick={() => onSave('rejected', role, false)}>拒绝加入</Button>}{member.status === 'active' && <Button variant="gray" disabled={busy} onClick={() => onSave('disabled', role, false)}>停用成员</Button>}</div>
      {['disabled', 'rejected'].includes(member.status) && <p className="text-body-sm text-label-muted">该成员需在公司状态页重新提交加入申请，审核后才能再次激活。</p>}
    </>}
  </li>
}
