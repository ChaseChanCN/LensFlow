import type { ReactNode } from 'react'
import { Navigate, useLocation, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { getOrder } from '@/api/orders'
import { ProtectedRoute } from '@/components/ProtectedRoute'
import { useAuthStore } from '@/stores/auth'
import { useBusinessSession } from './useBusinessSession'
import { hasPhotographerCapability, hasCompanyAccess, hasOrderPhotoWriteAccess } from '@/api/business'
import { Button, ErrorState, LoadingState } from '@/components/ui'

type BusinessMode = 'workspace' | 'onboarding' | 'platform' | 'members' | 'storefront'

export function BusinessRoute({ children, mode = 'workspace', write = false }: { children: ReactNode; mode?: BusinessMode; write?: boolean }) {
  return <ProtectedRoute><BusinessAccess mode={mode} write={write}>{children}</BusinessAccess></ProtectedRoute>
}
function BusinessAccess({ children, mode, write }: { children: ReactNode; mode: BusinessMode; write: boolean }) {
  const user = useAuthStore(state => state.user)
  const token = useAuthStore(state => state.token)
  const query = useBusinessSession()
  const location = useLocation()
  const { id } = useParams()
  const orderId = Number(id)
  const companyAccess = hasCompanyAccess(query.data)
  const needsOrderCheck = write && id !== undefined
  const orderScope = useQuery({
    queryKey: ['business-write-scope', user?.id, token, query.data?.company?.id, query.data?.company?.status,
      query.data?.membership?.role, query.data?.membership?.status, query.data?.membership?.is_photographer, orderId],
    queryFn: () => getOrder(orderId),
    enabled: needsOrderCheck && !query.isPending && !query.isError && user?.role === 'photographer'
      && (companyAccess || !!query.data?.legacy_access_available) && Number.isSafeInteger(orderId) && orderId > 0,
    retry: false, staleTime: 0,
  })
  if (user?.role === 'client' && mode !== 'onboarding') return <main className="mx-auto max-w-lg space-y-4 p-6"><h1 className="text-heading-lg font-semibold text-label">请使用客户客户端</h1><p className="text-label-muted">此 Web 为企业工作区。请在微信小程序或 HarmonyOS 中预约、选片和收片，客户账号不会获得企业权限。</p><Button onClick={() => { useAuthStore.getState().logout() }}>返回企业登录</Button></main>
  if (query.isPending) return <LoadingState label="正在核验公司权限" />
  if (query.isError) return <ErrorState title="公司权限核验失败，暂不开放企业数据" onRetry={() => { void query.refetch() }} />
  if (user?.role === 'admin') return mode === 'platform' ? <>{children}</> : <Navigate to="/platform/companies" replace />
  if (mode === 'platform') return <Navigate to="/dashboard" replace />
  if (mode === 'onboarding') return <>{children}</>
  if (!companyAccess && (!query.data?.legacy_access_available || location.pathname === '/dashboard')) return <Navigate to="/company/status" replace />
  if ((mode === 'members' || mode === 'storefront') && (!companyAccess || query.data?.membership?.role !== 'company_admin')) return <Navigate to="/dashboard" replace />
  if (needsOrderCheck && orderScope.isFetching) return <LoadingState label="正在核验订单权限" />
  if (needsOrderCheck && orderScope.isError) return <ErrorState title="暂时无法核验此订单的操作权限" onRetry={() => { void orderScope.refetch() }} />
  const orderWrite = orderScope.isSuccess && orderScope.data.id === orderId && hasOrderPhotoWriteAccess(query.data, orderScope.data)
  if (write && !(needsOrderCheck ? orderWrite : hasPhotographerCapability(query.data))) return <main className="mx-auto max-w-lg space-y-4 p-6"><h1 className="text-heading-lg font-semibold">当前成员为只读权限</h1><p className="text-label-muted">影像操作需要摄影师身份及订单授权。公司管理员可在成员管理中开启本人摄影师身份；历史订单仅保留原摄影师本人的操作权限。</p><a className="text-action-primary-strong underline" href="/orders">返回订单</a></main>
  return <>{children}</>
}
