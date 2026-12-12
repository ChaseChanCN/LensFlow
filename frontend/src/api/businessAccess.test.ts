import { describe, expect, it } from 'vitest'
import { hasOrderPhotoWriteAccess, hasPhotographerCapability, hasPersonalPhotoWorkAccess, hasBookingWriteAccess, hasBusinessWriteAccess, hasCompanyAccess, hasOrderWriteAccess, type BusinessSession, type MemberRole } from './business'

const user = { id: 8, name: '成员', role: 'photographer' as const, email: null, created_at: '' }
const company = { id: 3, name: '公司', description: null, contact_phone: null, status: 'approved' as const, founder_user_id: 7, reviewed_at: null, reviewed_by: null, review_reason: null, created_at: '', updated_at: '' }
function session(role: MemberRole = 'photographer'): BusinessSession {
  return { user, company, membership: { id: 4, user_id: 8, company_id: 3, name: '成员', role, status: 'active', is_bookable: false, created_at: '', approved_at: null }, legacy_access_available: true }
}

describe('company capabilities', () => {
  it('requires a verified matching B company membership', () => {
    const current = session()
    expect(hasCompanyAccess(current)).toBe(true)
    expect(hasCompanyAccess({ ...current, user: { ...user, role: 'admin' } })).toBe(false)
    expect(hasCompanyAccess({ ...current, user: { ...user, role: 'client' } })).toBe(false)
    expect(hasCompanyAccess({ ...current, membership: { ...current.membership!, user_id: 9 } })).toBe(false)
    expect(hasCompanyAccess({ ...current, membership: { ...current.membership!, company_id: 9 } })).toBe(false)
    expect(hasCompanyAccess({ ...current, company: { ...company, status: 'suspended' } })).toBe(false)
    expect(hasCompanyAccess({ ...current, membership: { ...current.membership!, status: 'disabled' } })).toBe(false)
  })
  it('never treats a legacy flag as company-wide write access', () => {
    expect(hasBusinessWriteAccess({ ...session(), company: null, membership: null })).toBe(false)
    expect(hasBusinessWriteAccess(session(), null)).toBe(false)
    expect(hasBusinessWriteAccess(session(), 9)).toBe(false)
    expect(hasBusinessWriteAccess(session(), 3)).toBe(true)
    expect(hasBusinessWriteAccess(session('staff'))).toBe(false)
  })
})

describe('authoritative order object capabilities', () => {
  const owned = { id: 11, company_id: 3, photographer_id: 8 }
  it('allows a company administrator across their company, including while unbookable', () => {
    expect(hasOrderWriteAccess(session('company_admin'), { ...owned, photographer_id: 9 })).toBe(true)
    expect(hasOrderWriteAccess(session('company_admin'), { ...owned, company_id: 9 })).toBe(false)
  })
  it('restricts photographers to their assigned company order', () => {
    expect(hasOrderWriteAccess(session(), owned)).toBe(true)
    expect(hasOrderWriteAccess(session(), { ...owned, photographer_id: 9 })).toBe(false)
    expect(hasOrderWriteAccess(session(), { ...owned, company_id: 9 })).toBe(false)
    expect(hasOrderWriteAccess(session('staff'), owned)).toBe(false)
  })
  it.each(['company_admin', 'photographer', 'staff'] as const)('preserves only the explicit historical owner for %s', role => {
    const current = session(role)
    expect(hasOrderWriteAccess(current, { ...owned, company_id: null })).toBe(true)
    expect(hasOrderWriteAccess(current, { ...owned, company_id: null, photographer_id: 9 })).toBe(false)
    expect(hasOrderWriteAccess({ ...current, company: null, membership: null }, { ...owned, company_id: null })).toBe(true)
    expect(hasOrderWriteAccess({ ...current, company: null, membership: null }, owned)).toBe(false)
  })
  it('fails closed for missing identity/tenancy or a non-B account', () => {
    expect(hasOrderWriteAccess(undefined, owned)).toBe(false)
    expect(hasOrderWriteAccess(session())).toBe(false)
    expect(hasOrderWriteAccess(session(), { ...owned, company_id: undefined })).toBe(false)
    expect(hasOrderWriteAccess(session(), { ...owned, id: 0 })).toBe(false)
    expect(hasOrderWriteAccess({ ...session(), user: { ...user, role: 'admin' } }, { ...owned, company_id: null })).toBe(false)
  })
})

describe('pending booking object capabilities', () => {
  const pending = { id: 12, company_id: 3, photographer_id: null, status: 'pending' }
  it('permits company administration and self/unassigned photographer scope only', () => {
    expect(hasBookingWriteAccess(session('company_admin'), { ...pending, photographer_id: 9 })).toBe(true)
    expect(hasBookingWriteAccess(session(), pending)).toBe(true)
    expect(hasBookingWriteAccess(session(), { ...pending, photographer_id: 8 })).toBe(true)
    expect(hasBookingWriteAccess(session(), { ...pending, photographer_id: 9 })).toBe(false)
    expect(hasBookingWriteAccess(session('staff'), pending)).toBe(false)
    expect(hasBookingWriteAccess(session('company_admin'), { ...pending, company_id: 9 })).toBe(false)
    expect(hasBookingWriteAccess(session(), { ...pending, status: 'confirmed' })).toBe(false)
  })
  it('does not expose unassigned historical or unknown-company bookings', () => {
    expect(hasBookingWriteAccess(session(), { ...pending, company_id: null })).toBe(false)
    expect(hasBookingWriteAccess(session(), { ...pending, company_id: null, photographer_id: 8 })).toBe(true)
    expect(hasBookingWriteAccess(session(), { ...pending, company_id: undefined, photographer_id: 8 })).toBe(false)
  })
})

it('requires explicit photographer capability independently from manager and bookability flags', () => {
  const admin=session('company_admin')
  const owned={id:11,company_id:3,photographer_id:8}
  expect(hasPhotographerCapability(admin)).toBe(false)
  expect(hasOrderWriteAccess(admin, owned)).toBe(true)
  expect(hasOrderPhotoWriteAccess(admin, owned)).toBe(false)
  expect(hasPersonalPhotoWorkAccess(admin,owned)).toBe(false)
  const dual={...admin,membership:{...admin.membership!,is_photographer:true,is_bookable:false}}
  expect(hasPhotographerCapability(dual)).toBe(true)
  expect(hasOrderPhotoWriteAccess(dual, owned)).toBe(true)
  expect(hasOrderPhotoWriteAccess(dual, {...owned, company_id:9})).toBe(false)
  expect(hasOrderPhotoWriteAccess({...dual, membership:{...dual.membership!, role:'staff'}}, owned)).toBe(false)
  expect(hasOrderPhotoWriteAccess({...dual, company:null, membership:null}, {...owned,company_id:null})).toBe(true)
  expect(hasPersonalPhotoWorkAccess(dual,owned)).toBe(true)
  expect(hasPersonalPhotoWorkAccess(dual,{...owned,photographer_id:9})).toBe(false)
  expect(hasPersonalPhotoWorkAccess(dual,{...owned,company_id:null})).toBe(false)
})
