import client from './client'
import type { User, ApiError } from '@/types'

export interface AuthResponse {
  access_token: string
  token_type: string
  user: User
}

export interface SmsCredentials {
  phone: string
  challenge_id: string
  code: string
}

export interface SmsChallenge {
  challenge_id: string
  expires_in: number
  resend_after: number
  delivery_status: 'accepted' | 'mock'
}

export async function requestSmsCode(phone: string, purpose: 'login' | 'register', signal?: AbortSignal): Promise<SmsChallenge> {
  const resp = await client.post('/api/v1/auth/sms/codes', { phone, purpose }, { signal })
  return resp.data
}

export async function register(data: SmsCredentials & { name: string; password: string }, signal?: AbortSignal): Promise<AuthResponse> {
  const resp = await client.post('/api/v1/auth/business/register', data, { signal })
  return resp.data
}

export async function login(data: SmsCredentials | {
  identifier: string
  password: string
}, signal?: AbortSignal): Promise<AuthResponse> {
  const resp = await client.post('/api/v1/auth/login', data, { signal })
  return resp.data
}

export async function linkSmsLogin(data: SmsCredentials & { email: string; password: string }, signal?: AbortSignal): Promise<AuthResponse> {
  const resp = await client.post('/api/v1/auth/sms/link-login', data, { signal })
  return resp.data
}

export async function logout(): Promise<void> {
  await client.post('/api/v1/auth/logout')
}

export async function getMe(signal?: AbortSignal): Promise<User> {
  const resp = await client.get('/api/v1/auth/me', { signal })
  return resp.data
}

export interface LoginEmailStatus { email: string | null; verified: boolean; verified_at: string | null; delivery_available: boolean }
export async function getLoginEmail(signal?: AbortSignal): Promise<LoginEmailStatus> {
  return (await client.get('/api/v1/auth/email', { signal })).data
}
export async function requestLoginEmail(email: string, password: string, signal?: AbortSignal): Promise<SmsChallenge> {
  return (await client.post('/api/v1/auth/email/codes', { email, password }, { signal })).data
}
export async function verifyLoginEmail(challenge_id: string, code: string, password: string, signal?: AbortSignal): Promise<LoginEmailStatus> {
  return (await client.post('/api/v1/auth/email/verify', { challenge_id, code, password }, { signal })).data
}
export async function unbindLoginEmail(password: string, signal?: AbortSignal): Promise<LoginEmailStatus> {
  return (await client.delete('/api/v1/auth/email', { data: { password }, signal })).data
}

export function extractErrorMessage(error: unknown): string {
  if (error && typeof error === 'object' && 'response' in error) {
    const resp = (error as { response?: { data?: ApiError } }).response
    if (typeof resp?.data?.message === 'string') {
      return resp.data.message
    }
  }
  if (error instanceof Error) {
    return error.message
  }
  return 'An unexpected error occurred'
}
