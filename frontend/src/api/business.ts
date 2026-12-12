import client from './client'
import type { User } from '@/types'
import type { AuthResponse, SmsCredentials } from './auth'
import type { Order } from './orders'
import type { Booking } from './bookings'

export type CompanyStatus = 'pending' | 'approved' | 'rejected' | 'suspended'
export type MemberRole = 'company_admin' | 'photographer' | 'staff'
export type MemberStatus = 'pending' | 'active' | 'rejected' | 'disabled'
export interface CompanyPublic { id: number; name: string; description: string | null; contact_phone: string | null }
export interface Company extends CompanyPublic { status: CompanyStatus; founder_user_id: number; reviewed_by: number | null; reviewed_at: string | null; review_reason: string | null; created_at: string; updated_at: string }
export interface Membership { id: number; company_id: number; user_id: number; name: string; role: MemberRole; status: MemberStatus; is_photographer?: boolean; is_bookable: boolean; created_at: string; approved_at: string | null }
export interface BusinessSession { user: User; company: Company | null; membership: Membership | null; legacy_access_available: boolean }
export interface CompanyInput { name: string; description?: string | null; contact_phone?: string | null }
export type CompanyChoice = { mode: 'create'; company: CompanyInput } | { mode: 'join'; company_id: number }
export type Photographer = { id: number; name: string }
export async function registerBusiness(data: SmsCredentials & { name: string; password: string } & CompanyChoice, signal?: AbortSignal): Promise<AuthResponse> {
  return (await client.post('/api/v1/business/register', data, { signal })).data
}
export async function loginBusiness(data: SmsCredentials, signal?: AbortSignal): Promise<AuthResponse> {
  return (await client.post('/api/v1/auth/login', data, { signal })).data
}
export async function getBusinessSession(signal?: AbortSignal): Promise<BusinessSession> {
  return (await client.get('/api/v1/business/session', { signal })).data
}
export async function searchCompanies(q = '', signal?: AbortSignal): Promise<CompanyPublic[]> {
  return (await client.get('/api/v1/companies', { params: { q, limit: 100 }, signal })).data
}
export async function listPhotographers(id: number, signal?: AbortSignal): Promise<Photographer[]> {
  return (await client.get(`/api/v1/companies/${id}/photographers`, { signal })).data
}
export async function createCompany(data: CompanyInput, resubmit = false): Promise<unknown> {
  return (await client.post(`/api/v1/business/company${resubmit ? '/resubmit' : ''}`, data)).data
}
export async function joinCompany(company_id: number): Promise<unknown> {
  return (await client.post('/api/v1/business/join', { company_id })).data
}
export async function listPlatformCompanies(status?: CompanyStatus): Promise<Company[]> {
  return (await client.get('/api/v1/platform/companies', { params: { status } })).data
}
export async function reviewCompany(id: number, expected_status: CompanyStatus, status: 'approved' | 'rejected' | 'suspended', reason?: string): Promise<Company> {
  return (await client.patch(`/api/v1/platform/companies/${id}/review`, { expected_status, status, reason })).data
}
export async function listMembers(): Promise<Membership[]> { return (await client.get('/api/v1/company/members')).data }
export async function reviewMember(id: number, data: { role: 'photographer' | 'staff'; status: 'active' | 'rejected' | 'disabled'; is_bookable: boolean }): Promise<Membership> {
  return (await client.patch(`/api/v1/company/members/${id}`, data)).data
}
export async function updateMemberBookability(id: number, is_bookable: boolean): Promise<Membership> {
  return (await client.patch(`/api/v1/company/members/${id}/bookability`, { is_bookable })).data
}
export async function updateMemberPhotographer(id: number, is_photographer: boolean): Promise<Membership> {
  return (await client.patch(`/api/v1/company/members/${id}/photographer`, { is_photographer })).data
}
export type BusinessOrderScope = Pick<Order, 'id' | 'company_id' | 'photographer_id'>
export type BusinessBookingScope = Pick<Booking, 'id' | 'company_id' | 'photographer_id' | 'status'>

export function hasCompanyAccess(session?: BusinessSession): boolean {
  return !!session && session.user?.role === 'photographer' && Number.isSafeInteger(session.user.id) && session.user.id > 0
    && session.company?.status === 'approved' && session.membership?.status === 'active'
    && ['company_admin', 'photographer', 'staff'].includes(session.membership.role)
    && session.membership.user_id === session.user.id
    && session.membership.company_id === session.company.id
}

/** Company-level UI capability only. A legacy flag never grants workspace writes. */
export function hasBusinessWriteAccess(session?: BusinessSession, companyId?: number | null): boolean {
  return hasCompanyAccess(session) && companyId !== null
    && (companyId === undefined || companyId === session?.company?.id)
    && (session?.membership?.role === 'company_admin' || session?.membership?.role === 'photographer')
}

/** Call only with an Order read from the authorized API, never a guessed company. */
export function hasOrderWriteAccess(session?: BusinessSession, order?: BusinessOrderScope | null): boolean {
  if (!session || session.user?.role !== 'photographer' || !order || !Number.isSafeInteger(order.id) || order.id <= 0) return false
  if (order.company_id === null) return order.photographer_id === session.user.id
  if (!hasBusinessWriteAccess(session, order.company_id) || order.company_id === undefined) return false
  return session.membership?.role === 'company_admin' || order.photographer_id === session.user.id
}

/** Photography is independent from management and customer bookability. */
export function hasPhotographerCapability(session?: BusinessSession): boolean {
  return hasCompanyAccess(session) && session?.membership?.is_photographer === true
    && ['company_admin', 'photographer'].includes(session.membership.role)
}

/** Image mutations need photography capability as well as order authorization. */
export function hasOrderPhotoWriteAccess(session?: BusinessSession, order?: BusinessOrderScope | null): boolean {
  if (!hasOrderWriteAccess(session, order)) return false
  // Historical NULL-company work retains its original owner permission.
  return order?.company_id === null || hasPhotographerCapability(session)
}

/** Personal creative focus additionally requires explicit assignment. */
export function hasPersonalPhotoWorkAccess(session?: BusinessSession, order?: BusinessOrderScope | null): boolean {
  return !!session && hasPhotographerCapability(session) && !!order && order.company_id === session.company?.id
    && order.photographer_id === session.user.id && hasOrderWriteAccess(session, order)
}

/** Pending bookings additionally allow a photographer to accept an unassigned request. */
export function hasBookingWriteAccess(session?: BusinessSession, booking?: BusinessBookingScope | null): boolean {
  if (!session || session.user?.role !== 'photographer' || !booking || booking.status !== 'pending'
    || !Number.isSafeInteger(booking.id) || booking.id <= 0) return false
  if (booking.company_id === null) return booking.photographer_id === session.user.id
  if (!hasBusinessWriteAccess(session, booking.company_id) || booking.company_id === undefined) return false
  return session.membership?.role === 'company_admin'
    || booking.photographer_id === null || booking.photographer_id === session.user.id
}
