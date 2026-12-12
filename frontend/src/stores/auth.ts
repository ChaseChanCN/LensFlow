import { create } from 'zustand'
import type { User } from '@/types'

interface AuthState {
  user: User | null
  token: string | null
  isAuthenticated: boolean
  verifiedToken: string | null
  setUser: (user: User | null) => void
  setToken: (token: string | null) => void
  setSession: (user: User, token: string) => void
  logout: () => void
}

const persistedUser = (() => {
  try {
    const raw = localStorage.getItem('user')
    return raw ? (JSON.parse(raw) as User) : null
  } catch {
    return null
  }
})()

export const useAuthStore = create<AuthState>((set) => ({
  user: persistedUser,
  token: localStorage.getItem('access_token'),
  isAuthenticated: !!localStorage.getItem('access_token'),
  verifiedToken: null,
  setUser: (user) => {
    if (user) {
      localStorage.setItem('user', JSON.stringify(user))
    } else {
      localStorage.removeItem('user')
    }
    set((state) => ({ user, isAuthenticated: !!user && !!state.token }))
  },
  setToken: (token) => {
    if (token) {
      localStorage.setItem('access_token', token)
    } else {
      localStorage.removeItem('access_token')
    }
    set((state) => ({ token, isAuthenticated: !!token && !!state.user, verifiedToken: state.token === token ? state.verifiedToken : null }))
  },
  setSession: (user, token) => {
    localStorage.setItem('access_token', token)
    localStorage.setItem('user', JSON.stringify(user))
    set({ user, token, isAuthenticated: true, verifiedToken: token })
  },
  logout: () => {
    localStorage.removeItem('access_token')
    localStorage.removeItem('user')
    set({ user: null, token: null, isAuthenticated: false, verifiedToken: null })
  },
}))
