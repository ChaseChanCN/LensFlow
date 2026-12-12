import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { listPlatformCompanies, reviewCompany, type Company, type CompanyStatus } from '@/api/business'
import { extractErrorMessage } from '@/api/auth'
import { Layout } from '@/components/Layout'
import { WorkspaceHeader } from '@/components/workspace/WorkspaceHeader'
import { Button, EmptyState, ErrorState, Input, LoadingState } from '@/components/ui'

const labels: Record<CompanyStatus, string> = { pending: '待审核', approved: '已审核', rejected: '已拒绝', suspended: '已暂停' }
export function PlatformCompaniesPage() {
  const [filter, setFilter] = useState<CompanyStatus | ''>('pending')
  const [error, setError] = useState('')
  const client = useQueryClient()
  const query = useQuery({ queryKey: ['platform-companies', filter], queryFn: () => listPlatformCompanies(filter || undefined) })
  const mutation = useMutation({ mutationFn: ({ company, status, reason }: { company: Company; status: 'approved' | 'rejected' | 'suspended'; reason: string }) => reviewCompany(company.id, company.status, status, reason || undefined), onSuccess: () => { void client.invalidateQueries({ queryKey: ['platform-companies'] }) }, onError: caught => setError(extractErrorMessage(caught)) })
  return <Layout><div className="workspace-redesign-page">
    <WorkspaceHeader title="公司入驻审核" />
    <div className="pro-filter-tabs mb-4" role="group" aria-label="公司状态筛选">
      <Button variant="plain" density="compact" aria-pressed={!filter} onClick={() => setFilter('')}>全部</Button>
      {(Object.keys(labels) as CompanyStatus[]).map(status =>
        <Button key={status} variant="plain" density="compact" aria-pressed={filter === status} onClick={() => setFilter(status)}>{labels[status]}</Button>)}
    </div>
    {error && <p role="alert" className="text-error-label">{error}</p>}
    {query.isPending ? <LoadingState label="正在加载公司申请" /> : query.isError ? <ErrorState title="公司申请加载失败" onRetry={() => { void query.refetch() }} /> : !query.data?.length ? <EmptyState title="暂无符合条件的公司" /> : <ul className="space-y-4">{query.data.map(company => <CompanyReviewRow key={company.id} company={company} busy={mutation.isPending} onReview={(status, reason) => { setError(''); mutation.mutate({ company, status, reason }) }} />)}</ul>}
  </div></Layout>
}
function CompanyReviewRow({ company, busy, onReview }: { company: Company; busy: boolean; onReview: (status: 'approved' | 'rejected' | 'suspended', reason: string) => void }) {
  const [reason, setReason] = useState('')
  return <li className="space-y-3 rounded-[16px] bg-system-bg p-4 sm:p-6"><div className="flex flex-wrap items-baseline justify-between gap-2"><h2 className="break-words font-semibold">{company.name}</h2><span className="text-body-sm text-label-muted">#{company.id} · {labels[company.status]}</span></div>{company.description && <p>{company.description}</p>}<p className="text-body-sm text-label-muted">申请人 #{company.founder_user_id} · {new Date(company.created_at).toLocaleString()}</p>{company.contact_phone && <p>公开联系电话：{company.contact_phone}</p>}{company.review_reason && <p>上次审核说明：{company.review_reason}</p>}
    {company.status !== 'rejected' && <><Input label={`公司 #${company.id} 审核说明`} value={reason} maxLength={1000} onChange={event => setReason(event.target.value)} placeholder="拒绝时必填" /><div className="flex flex-wrap gap-2">{company.status === 'pending' && <><Button disabled={busy} onClick={() => onReview('approved', reason)}>通过入驻</Button><Button variant="gray" disabled={busy || !reason.trim()} onClick={() => onReview('rejected', reason)}>拒绝申请</Button></>}{company.status === 'approved' && <Button variant="gray" disabled={busy} onClick={() => onReview('suspended', reason)}>暂停公司</Button>}{company.status === 'suspended' && <Button disabled={busy} onClick={() => onReview('approved', reason)}>恢复公司</Button>}</div></>}
  </li>
}
