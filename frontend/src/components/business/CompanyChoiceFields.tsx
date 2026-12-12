import { useQuery } from '@tanstack/react-query'
import { searchCompanies, type CompanyChoice } from '@/api/business'
import { Button, Input, Select, Textarea } from '@/components/ui'
import { useState } from 'react'

export function CompanyChoiceFields({ value, onChange, disabled = false, resubmit = false, guided = false }: { value: CompanyChoice; onChange: (value: CompanyChoice) => void; disabled?: boolean; resubmit?: boolean; guided?: boolean }) {
  const [search, setSearch] = useState('')
  const query = useQuery({ queryKey: ['public-companies', search], queryFn: ({ signal }) => searchCompanies(search, signal), enabled: value.mode === 'join', retry: false })
  return <fieldset disabled={disabled} className="space-y-4 min-w-0">
    <legend className="mb-3 font-medium text-label">{resubmit ? '重新提交公司入驻申请' : '选择你的公司'}</legend>
    {!resubmit && <div className={guided ? 'pro-company-choices' : 'flex flex-wrap gap-2'} role="group" aria-label="公司关联方式">
      <Button type="button" size="sm" variant={value.mode === 'join' ? 'tinted' : 'plain'} aria-pressed={value.mode === 'join'} onClick={() => onChange({ mode: 'join', company_id: 0 })}>{guided ? <span>加入已有公司<small>已有团队 · 由公司管理员审核</small></span> : '加入已有公司'}</Button>
      <Button type="button" size="sm" variant={value.mode === 'create' ? 'tinted' : 'plain'} aria-pressed={value.mode === 'create'} onClick={() => onChange({ mode: 'create', company: { name: '' } })}>{guided ? <span>创建新公司<small>入驻平台 · 审核后成为管理员</small></span> : '创建新公司'}</Button>
    </div>}
    {value.mode === 'join' ? <>
      <Input label="搜索已审核公司" value={search} maxLength={100} onChange={event => setSearch(event.target.value)} placeholder="输入摄影工作室或公司名称" />
      {query.isPending ? <p role="status">正在查询已审核公司…</p> : query.isError ? <div role="alert">公司目录加载失败。<Button type="button" variant="plain" onClick={() => { void query.refetch() }}>重试</Button></div> : <>
        <Select label="申请加入的公司" value={value.company_id || ''} required onChange={event => onChange({ mode: 'join', company_id: Number(event.target.value) })}>
          <option value="">请选择公司</option>{query.data?.map(company => <option value={company.id} key={company.id}>{company.name}</option>)}
        </Select>
        {query.data?.length === 0 && <p className="text-body-sm text-label-muted">没有找到已审核公司，可以选择创建新公司。</p>}
        <p className="text-body-sm text-label-muted">加入申请需要公司管理员确认。审核前无法查看公司客户资料。</p>
      </>}
    </> : <>
      <Input label="公司 / 工作室名称" value={value.company.name} required minLength={2} maxLength={100} onChange={event => onChange({ mode: 'create', company: { ...value.company, name: event.target.value } })} />
      <Textarea label="公司介绍" value={value.company.description ?? ''} maxLength={2000} rows={3} onChange={event => onChange({ mode: 'create', company: { ...value.company, description: event.target.value || null } })} />
      <Input label="公开联系电话（选填）" type="tel" value={value.company.contact_phone ?? ''} minLength={5} maxLength={20} pattern="[+0-9 ()-]+" onChange={event => onChange({ mode: 'create', company: { ...value.company, contact_phone: event.target.value || null } })} />
      <p className="text-body-sm text-label-muted">平台审核通过后，你将成为公司管理员。此申请是 LensFlow 平台入驻登记。</p>
    </>}
  </fieldset>
}
