import { isAxiosError } from 'axios'
import client from './client'

export interface PasswordStatus {
  has_password: boolean
  can_initialize: boolean
  sms_available: boolean
  masked_phone: string | null
}

export interface InitializationChallenge {
  challenge_id: string
  action_proof: string
  expires_in: number
  resend_after: number
  delivery_status: 'accepted' | 'mock' | 'unknown'
}

export interface InitializePasswordRequest {
  challenge_id: string
  action_proof: string
  code: string
  new_password: string
  confirm_password: string
}

export async function getPasswordStatus(signal?: AbortSignal): Promise<PasswordStatus> {
  return (await client.get('/api/v1/auth/password', { signal })).data
}

export async function requestInitializationCode(signal?: AbortSignal): Promise<InitializationChallenge> {
  try {
    return (await client.post('/api/v1/auth/password/initialization-code', {}, { signal })).data
  } catch (error) {
    // A timed-out paid send may have arrived. Preserve the one-shot challenge;
    // never turn uncertainty into a successful send or an automatic retry.
    if (isAxiosError(error) && error.response?.status === 503 && error.response.data?.code === 'SMS_SEND_UNCERTAIN') {
      const detail = error.response.data.detail
      if (detail && typeof detail.challenge_id === 'string' && typeof detail.action_proof === 'string'
        && /^[a-f0-9]{32}$/.test(detail.challenge_id) && /^[a-f0-9]{64}$/.test(detail.action_proof)
        && Number.isFinite(detail.expires_in) && detail.expires_in > 0
        && Number.isFinite(detail.retry_after) && detail.retry_after > 0) {
        return { challenge_id: detail.challenge_id, action_proof: detail.action_proof, expires_in: detail.expires_in,
          resend_after: detail.retry_after, delivery_status: 'unknown' }
      }
    }
    throw error
  }
}

export async function initializePassword(data: InitializePasswordRequest, signal?: AbortSignal): Promise<{ initialized: true }> {
  return (await client.post('/api/v1/auth/password/initialize', data, { signal })).data
}
