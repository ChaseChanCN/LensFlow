import axios, { AxiosError, type AxiosInstance } from 'axios'
import { useAuthStore } from '@/stores/auth'

const baseURL = import.meta.env.VITE_API_BASE_URL || ''

const client: AxiosInstance = axios.create({
  baseURL,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
})

client.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

export interface ApiError {
  code: string
  message: string
  detail: string
}

client.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiError>) => {
    // A rejected OTP/password is a form error. An old request must never log
    // out a newer account whose token replaced the one used by that request.
    const authorization = error.config?.headers?.Authorization
    const currentToken = useAuthStore.getState().token
    const authFormRequest = /\/api\/v1\/(?:auth\/(?:login|register|business\/register|sms\/|wechat\/|email)|business\/(?:login|register))/.test(error.config?.url || '')
    if (error.response?.status === 401 && !authFormRequest && currentToken && authorization === `Bearer ${currentToken}`) {
      useAuthStore.getState().logout()
      if (!['/login', '/register'].includes(window.location.pathname)) {
        window.location.href = '/login'
      }
    }
    return Promise.reject(error)
  },
)

export default client
