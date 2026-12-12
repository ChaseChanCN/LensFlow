import { useRef, useState } from 'react'
import { isAxiosError } from 'axios'
import { Link } from 'react-router-dom'
import { createCompany, joinCompany, hasCompanyAccess, type CompanyChoice, type BusinessSession } from '@/api/business'
import { extractErrorMessage } from '@/api/auth'
import { useBusinessSession } from '@/components/business/useBusinessSession'
import { CompanyChoiceFields } from '@/components/business/CompanyChoiceFields'
import { Layout } from '@/components/Layout'
import { WorkspaceHeader } from '@/components/workspace/WorkspaceHeader'
import { Button, ErrorState, LoadingState } from '@/components/ui'

const states = { pending: '等待审核', approved: '已审核', rejected: '未通过审核', suspended: '公司已暂停', active: '成员已激活', disabled: '成员已停用' }
export function CompanyStatusPage() {
  const query = useBusinessSession()
  const session = !query.isError ? query.data : undefined
  return <Layout><div className="workspace-redesign-page pro-onboarding">
    <WorkspaceHeader title={hasCompanyAccess(session) ? '公司概况与状态' : '企业入驻'} description={hasCompanyAccess(session) ? '当前企业和成员资格，以平台核验结果为准。' : '关联你的摄影团队，开始处理预约与影像工作。'} />
    {query.isPending ? <LoadingState label="正在读取公司状态" /> : query.isError || !session ? <ErrorState title="公司状态读取失败" onRetry={() => { void query.refetch() }} />
      : <CompanyAccess key={`${session.user.id}:${session.company?.id}:${session.company?.status}:${session.membership?.status}`} session={session} refresh={() => query.refetch()} fetching={query.isFetching} />}
  </div></Layout>
}
function CompanyAccess({ session, refresh, fetching }: { session: BusinessSession; refresh: () => Promise<unknown>; fetching: boolean }) {
  const { company, membership: member } = session
  const active = hasCompanyAccess(session)
  const suspended = company?.status === 'suspended'
  const companyPending = company?.status === 'pending'
  const joining = !companyPending && member?.status === 'pending'
  const pending = companyPending || joining
  const resubmit = company?.status === 'rejected' && company.founder_user_id === session.user.id
  const canApply = !active && !suspended && !pending && (!member || ['rejected', 'disabled'].includes(member.status))
  const [choice, setChoice] = useState<CompanyChoice>(() => resubmit ? { mode: 'create', company: { name: company.name, description: company.description, contact_phone: company.contact_phone } } : { mode: 'join', company_id: 0 })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [submitted, setSubmitted] = useState(false)
  const writeLock = useRef(false)
  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (writeLock.current || !canApply || submitted) return
    writeLock.current = true; setBusy(true); setError('')
    try {
      if (choice.mode === 'join') await joinCompany(choice.company_id)
      else await createCompany(choice.company, !!resubmit)
      setSubmitted(true)
      await refresh()
    } catch (caught) {
      const status = isAxiosError(caught) ? caught.response?.status : undefined
      if (!status || status >= 500 || status === 409) setSubmitted(true)
      setError(extractErrorMessage(caught))
    } finally { writeLock.current = false; setBusy(false) }
  }
  const statusTitle = active ? '企业访问已开通' : suspended ? '企业业务访问已暂停' : companyPending ? '企业入驻申请待审核' : joining ? '加入企业申请待审核' : member?.status === 'disabled' ? '成员资格已停用' : company?.status === 'rejected' || member?.status === 'rejected' ? '申请未通过审核' : '尚未关联企业'
  return <>
    <section className="pro-access-status" aria-label="当前账户与企业状态">
      <div className="pro-access-heading"><span className={`pro-stage-dot ${active ? 'is-active' : ''}`} aria-hidden="true" /><h2>{statusTitle}</h2></div>
      <dl className="pro-access-facts"><div><dt>当前账户</dt><dd>{session.user.name}</dd></div><div><dt>关联企业</dt><dd>{company?.name ?? '尚未选择'}</dd></div>
        {company && <div><dt>企业状态</dt><dd>{states[company.status]}</dd></div>}{member && <div><dt>成员状态</dt><dd>{states[member.status]}</dd></div>}
        {active && <div><dt>公司身份</dt><dd>{member?.role === 'company_admin' ? '公司管理员' : member?.role === 'staff' ? '员工 · 只读' : '摄影师'}{member?.is_bookable ? ' · 已开放客户预约' : ''}</dd></div>}
      </dl>
      {companyPending && <p>由 LensFlow 平台审核公司入驻申请。审核通过后，创始人可进入企业工作区；此时无需再次提交申请。</p>}
      {joining && <p>由 {company?.name} 的公司管理员审核加入申请。请联系管理员核验身份，审核前无法查看公司业务。</p>}
      {suspended && <p>当前无法进入企业业务，请联系平台管理员核实恢复条件。此页面不能自行恢复或重新创建公司绕过暂停状态。</p>}
      {company?.status === 'rejected' && company.review_reason && <p className="pro-rejection">公司审核说明：{company.review_reason}</p>}
      {member?.status === 'rejected' && company?.status !== 'rejected' && <p>加入申请未通过；接口未提供成员拒绝原因，请联系公司管理员核实后再申请。</p>}
      {member?.status === 'disabled' && !suspended && <p>请先联系公司管理员确认恢复安排，重新申请仍需审核。</p>}
      {active ? <Link className="workspace-action-link" to="/dashboard">进入企业工作台 →</Link> : (pending || suspended) && <Button variant="gray" loading={fetching} onClick={() => { void refresh() }}>刷新审核状态</Button>}
    </section>
    {canApply && !submitted && <section className="pro-application" aria-labelledby="pro-application-heading"><div className="pro-section-title"><span>下一步</span><h2 id="pro-application-heading">{resubmit ? '修改资料并重新提交' : '选择加入或创建企业'}</h2><p>{resubmit ? '保留同一企业申请，补充平台要求的资料。' : '已有工作室请选择加入；作为创始人入驻请选择创建。'}</p></div>
      <form onSubmit={submit}><CompanyChoiceFields value={choice} onChange={setChoice} disabled={busy} resubmit={!!resubmit} guided />
        {error && <p role="alert" className="pro-form-error">{error}</p>}
        <div className="pro-submit-row"><Button type="submit" loading={busy} disabled={busy || (choice.mode === 'join' && !choice.company_id)}>提交公司申请</Button><p>{choice.mode === 'join' ? '提交后等待公司管理员审核' : '提交后等待平台审核'}</p></div>
      </form></section>}
    {submitted && <section className="pro-access-status"><h2>{error ? '需要核实申请结果' : '申请已提交'}</h2><p role="status">请读取最新状态，不要重复提交申请。</p>{error && <p role="alert">{error}</p>}<Button variant="gray" loading={fetching} onClick={() => { void refresh() }}>刷新审核状态</Button></section>}
    {session.legacy_access_available && <aside className="pro-legacy-access"><h2>本人历史订单</h2><p>历史订单保留原有对象权限，不属于当前企业。此入口不会开通企业访问。</p><Link className="workspace-secondary-link" to="/orders">查看历史订单 →</Link></aside>}
  </>
}
