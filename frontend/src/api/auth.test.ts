import { AxiosError, AxiosHeaders } from 'axios'
import { beforeEach, expect, it, vi } from 'vitest'
import client from './client'
import { login, register, requestSmsCode, linkSmsLogin, extractErrorMessage } from './auth'
import { useAuthStore } from '@/stores/auth'

const user = { id: 1, email: null, name: 'C', password: 'generated-in-test', role: 'client' as const, created_at: '' }
beforeEach(() => { useAuthStore.getState().logout(); localStorage.clear() })

it('handles an offline Axios error without dereferencing a missing response', () => {
  expect(extractErrorMessage(new AxiosError('Network Error', 'ERR_NETWORK'))).toBe('Network Error')
})

it('uses the existing authenticated client with the actual SMS contract and AbortSignal', async () => {
  const calls: { url?: string; data?: unknown; signal?: unknown }[] = []
  client.defaults.adapter = async config => {
    calls.push({ url: config.url, data: JSON.parse(config.data), signal: config.signal })
    return { config, status: 200, statusText: 'OK', data: {}, headers: {} }
  }
  const signal = new AbortController().signal
  const credentials = { phone: '13800138000', challenge_id: 'a'.repeat(32), code: '123456' }
  await requestSmsCode(credentials.phone, 'register', signal)
  await register({ ...credentials, name: 'C', password: 'generated-in-test' }, signal)
  await login(credentials, signal)
  await linkSmsLogin({ ...credentials, email: 'old@example.com', password: 'private' }, signal)
  expect(calls.map(row => row.url)).toEqual(['/api/v1/auth/sms/codes', '/api/v1/auth/business/register', '/api/v1/auth/login', '/api/v1/auth/sms/link-login'])
  expect(calls[0].data).toEqual({ phone: credentials.phone, purpose: 'register' })
  expect(calls.every(row => row.signal === signal)).toBe(true)
})

it('does not log out an authenticated account for a rejected OTP form', async () => {
  useAuthStore.getState().setSession(user, 'existing')
  client.defaults.adapter = async config => {
    throw new AxiosError('invalid OTP', 'ERR_BAD_REQUEST', config, undefined, { status: 401, statusText: 'Unauthorized', config, data: { message: '验证码无效' }, headers: {} })
  }
  await expect(login({ phone: '13800138000', code: '000000', challenge_id: 'a'.repeat(32) })).rejects.toBeDefined()
  expect(useAuthStore.getState().token).toBe('existing')
})

it('does not let a stale business 401 clear a newer account', async () => {
  useAuthStore.getState().setSession(user, 'new')
  const handler = vi.fn()
  // A response can arrive with the Authorization used before the account switch.
  client.defaults.adapter = async config => {
    config.headers = AxiosHeaders.from({ Authorization: 'Bearer old' })
    handler()
    throw new AxiosError('expired', 'ERR_BAD_REQUEST', config, undefined, { status: 401, statusText: 'Unauthorized', config, data: {}, headers: {} })
  }
  await expect(client.get('/api/v1/orders')).rejects.toBeDefined()
  expect(handler).toHaveBeenCalledOnce()
  expect(useAuthStore.getState().user?.id).toBe(1)
  expect(useAuthStore.getState().token).toBe('new')
})
