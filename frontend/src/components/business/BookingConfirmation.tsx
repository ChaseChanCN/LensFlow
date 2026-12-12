import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { isAxiosError } from 'axios'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { confirmBooking, getBooking, type Booking } from '@/api/bookings'
import { listOrders, type Order } from '@/api/orders'
import { listPhotographers, hasBookingWriteAccess } from '@/api/business'
import { extractErrorMessage } from '@/api/auth'
import { useAuthStore } from '@/stores/auth'
import { bookingOrderResult } from '@/utils/bookingOrder'
import { withBusinessReturn } from '@/utils/businessNavigation'
import { useBusinessSession } from './useBusinessSession'
import { Button, Select } from '@/components/ui'

type ReadState = 'idle' | 'loading' | 'ready' | 'missing' | 'ambiguous' | 'error'

/** The only write entry is mounted by BookingDetailPage. Result recovery is GET-only. */
export function BookingConfirmation({ booking, returnTo = `/bookings/${booking.id}`, onBookingChanged }: {
  booking: Booking
  returnTo?: string
  onBookingChanged?: (value: Booking) => void
}) {
  const user = useAuthStore(state => state.user)
  const token = useAuthStore(state => state.token)
  const session = useBusinessSession()
  const admin = session.data?.membership?.role === 'company_admin'
  const client = useQueryClient()
  const [selected, setSelected] = useState(String(booking.photographer_id ?? ''))
  const [error, setError] = useState('')
  const [working, setWorking] = useState(false)
  const [locked, setLocked] = useState(false)
  const [readState, setReadState] = useState<ReadState>('idle')
  const [readMessage, setReadMessage] = useState('')
  const [current, setCurrent] = useState<Booking>()
  const [order, setOrder] = useState<Order>()
  const writeStarted = useRef(false)
  const readStarted = useRef(false)
  const initialRead = useRef(false)
  const alive = useRef(true)
  const identity = `${user?.id}:${token}:${booking.id}:${session.data?.company?.id}:${session.data?.company?.status}:${session.data?.membership?.role}:${session.data?.membership?.status}`
  const identityRef = useRef(identity)
  const changedRef = useRef(onBookingChanged)
  useLayoutEffect(() => { identityRef.current = identity; changedRef.current = onBookingChanged }, [identity, onBookingChanged])
  useEffect(() => { alive.current = true; return () => { alive.current = false } }, [])
  const value = current ?? booking
  const canWrite = hasBookingWriteAccess(session.data, value)
  const photographers = useQuery({
    queryKey: ['company-photographers', value.company_id],
    queryFn: ({ signal }) => listPhotographers(value.company_id!, signal),
    enabled: canWrite && !!value.company_id && !locked,
    retry: false, staleTime: 0,
  })
  const assignment = admin ? Number(selected) : user?.id
  const available = !value.company_id || (photographers.isSuccess && !photographers.isFetching && photographers.data.some(person => person.id === assignment))

  const refreshResult = async (): Promise<Booking | undefined> => {
    if (readStarted.current) return undefined
    readStarted.current = true
    const owned = identityRef.current
    const active = () => alive.current && identityRef.current === owned
    setReadState('loading'); setReadMessage(''); setOrder(undefined)
    try {
      const fresh = await getBooking(booking.id)
      if (!active()) return undefined
      if (fresh.id !== booking.id || fresh.client_id !== booking.client_id || fresh.company_id !== booking.company_id) throw new Error('预约读取结果与当前地址或归属不一致，请重新核对。')
      setCurrent(fresh)
      changedRef.current?.(fresh)
      void client.invalidateQueries({ queryKey: ['bookings'] })
      if (fresh.status !== 'confirmed') {
        setReadState('error')
        setReadMessage(fresh.status === 'pending' ? '服务端当前仍为待确认。请先核实此次操作结果，不要重复提交确认。' : '预约当前状态已改变，请查看最新信息。')
        return fresh
      }
      const result = bookingOrderResult(fresh, await listOrders())
      if (!active()) return undefined
      setReadState(result.state)
      if (result.state === 'ready') setOrder(result.order)
      else setReadMessage(result.state === 'missing' ? '预约已确认，暂未读取到关联订单。可以重新读取，无需再次确认预约。' : result.state === 'ambiguous' ? '读取到多个关联订单，暂不提供跳转。请重新读取或联系管理员核对。' : '关联订单信息与预约不一致，暂不提供跳转。请重新读取。')
      return fresh
    } catch (caught) {
      if (active()) {
        setReadState('error')
        setReadMessage(`读取确认结果失败。${extractErrorMessage(caught)} 请重新读取，不要重复确认。`)
      }
      return undefined
    } finally { readStarted.current = false }
  }
  const refreshRef = useRef(refreshResult)
  useLayoutEffect(() => { refreshRef.current = refreshResult })
  useEffect(() => {
    if (booking.status === 'confirmed' && !initialRead.current) {
      initialRead.current = true
      void refreshRef.current()
    }
  }, [booking.status])

  const confirm = async () => {
    if (writeStarted.current || locked || !canWrite || !assignment || !available) return
    writeStarted.current = true
    initialRead.current = true
    const owned = identityRef.current
    const active = () => alive.current && identityRef.current === owned
    setWorking(true); setLocked(true); setError('')
    try {
      // No automatic retry: a committed confirmation must only be recovered by reads.
      const response = await confirmBooking(booking.id, assignment)
      if (!active()) return
      if (response.id !== booking.id || response.status !== 'confirmed') throw new Error('确认响应无法核对，请读取预约当前状态。')
      await refreshResult()
      void client.invalidateQueries({ queryKey: ['orders'] })
    } catch (caught) {
      if (!active()) return
      const status = isAxiosError(caught) ? caught.response?.status : undefined
      setError(status === 409 ? '预约状态已改变，正在读取服务端当前结果。' : status === 422 ? '摄影师预约资格可能已变化，正在刷新预约与摄影师目录。' : `确认结果需要核实。${extractErrorMessage(caught)}`)
      const fresh = await refreshResult()
      if (!active()) return
      if (status === 422 && fresh?.status === 'pending') {
        setSelected('')
        await photographers.refetch()
        if (!active()) return
        writeStarted.current = false
        setLocked(false)
        setReadState('idle')
        setReadMessage('')
        setError('请根据最新目录重新选择可预约摄影师，再确认本次预约。')
      }
      if (status === 403) void session.refetch()
    } finally { if (active()) setWorking(false) }
  }

  if (value.status === 'confirmed' || locked) return <section className="space-y-3 min-w-0" aria-label="预约确认结果">
    {value.status === 'confirmed' && <p role="status" className="font-medium">预约已确认</p>}
    {error && <p role="alert" className="text-body-sm text-error-label">{error}</p>}
    {working || readState === 'loading' ? <p role="status">正在核对预约与关联订单，请勿重复确认。</p> : order && readState === 'ready' ? <Link className="workspace-action-link" to={withBusinessReturn(`/orders/${order.id}`, '/orders')}>进入订单 #{order.id} →</Link> : <>
      {readMessage && <p role="alert" className="text-body-sm text-label-muted">{readMessage}</p>}
      <Button type="button" variant="gray" onClick={() => { void refreshResult() }}>重新读取订单</Button>
    </>}
  </section>
  if (!canWrite) return null
  const unavailablePreference = !!value.company_id && !!selected && photographers.isSuccess && !photographers.data.some(person => person.id === Number(selected))
  return <section className="space-y-3 min-w-0" aria-label="分配并确认预约">
    <h2 className="text-heading-sm font-medium">核对并确认预约</h2>
    {admin && value.company_id && <Select label={`预约 #${booking.id} 分配摄影师`} value={selected} disabled={photographers.isFetching || working} onChange={event => { setSelected(event.target.value); setError('') }}><option value="">选择本公司可预约摄影师</option>{photographers.data?.map(person => <option key={person.id} value={person.id}>{person.name}</option>)}</Select>}
    {!admin && <p className="text-body-sm text-label-muted">你只能接受本人可处理的预约。确认后由你负责该订单。</p>}
    {photographers.isError && <p role="alert" className="text-error-label">摄影师目录加载失败。<Button size="sm" variant="plain" onClick={() => { void photographers.refetch() }}>重试</Button></p>}
    {unavailablePreference && <p role="alert" className="text-body-sm text-label-muted">原意向摄影师当前不可预约，请按最新目录重新选择。</p>}
    {admin && photographers.isSuccess && !photographers.data.length && <p className="text-body-sm text-label-muted">暂无可分配的摄影师。请在成员管理中开启摄影师或管理员的“允许客户预约”。<Link className="workspace-secondary-link ml-2" to={withBusinessReturn('/company/members', returnTo)}>设置成员与预约资格 →</Link></p>}
    {value.company_id && <Button type="button" variant="plain" size="sm" disabled={photographers.isFetching} onClick={() => { void photographers.refetch() }}>刷新摄影师列表</Button>}
    <Button effect="glass" variant="tinted" density="compact" type="button" aria-label={`确认预约 #${booking.id}`} disabled={!assignment || !available || working} loading={working} onClick={() => { void confirm() }}>确认预约并建立订单</Button>
    {error && <p role="alert" className="text-error-label text-body-sm">{error}</p>}
  </section>
}
