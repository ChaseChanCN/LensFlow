import type { SmsChallenge } from '@/api/auth'

export interface SmsState {
  phone: string
  code: string
  challenge: SmsChallenge | null
}

export const emptySms: SmsState = { phone: '', code: '', challenge: null }
