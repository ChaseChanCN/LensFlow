import { Navigate, useSearchParams } from 'react-router-dom'

/** Compatibility export only; App keeps the existing protected order routes. */
export function UnifiedPhotoWorkspace() {
  const [search] = useSearchParams()
  const orderId = Number(search.get('order'))
  return <Navigate to={Number.isSafeInteger(orderId) && orderId > 0 ? '/orders/' + orderId + '/library' : '/orders'} replace />
}
