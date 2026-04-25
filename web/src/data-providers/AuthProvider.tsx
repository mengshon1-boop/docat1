import React, { createContext, useContext, useState, useCallback, ReactNode, useEffect } from 'react'
import type { User, UserLogin, UserRegister, UserResponse, Share, ShareCreate, ShareResponse, ProjectPermission, PermissionCreate, ApiResponse, Role } from '../models/AuthModels'

interface AuthContextType {
  user: User | null
  token: string | null
  isLoading: boolean
  login: (data: UserLogin) => Promise<{ success: boolean; message: string }>
  register: (data: UserRegister) => Promise<{ success: boolean; message: string }>
  logout: () => void
  getCurrentUser: () => Promise<void>
  createShare: (data: ShareCreate) => Promise<{ success: boolean; message: string; shareUrl?: string; token?: string }>
  revokeShare: (token: string) => Promise<{ success: boolean; message: string }>
  getAllShares: () => Promise<Share[]>
  getProjectPermissions: (project: string) => Promise<ProjectPermission[]>
  grantPermission: (data: PermissionCreate) => Promise<{ success: boolean; message: string }>
  revokePermission: (project: string, username: string) => Promise<{ success: boolean; message: string }>
  getAllUsers: () => Promise<User[]>
}

const AuthContext = createContext<AuthContextType | undefined>(undefined)

const TOKEN_KEY = 'docat_auth_token'
const USER_KEY = 'docat_user'

export function AuthProvider({ children }: { children: ReactNode }): React.JSX.Element {
  const [user, setUser] = useState<User | null>(null)
  const [token, setToken] = useState<string | null>(null)
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    const savedToken = localStorage.getItem(TOKEN_KEY)
    const savedUser = localStorage.getItem(USER_KEY)
    
    if (savedToken && savedUser) {
      try {
        setToken(savedToken)
        setUser(JSON.parse(savedUser))
      } catch {
        localStorage.removeItem(TOKEN_KEY)
        localStorage.removeItem(USER_KEY)
      }
    }
    setIsLoading(false)
  }, [])

  const getAuthHeaders = useCallback((): Record<string, string> => {
    if (token) {
      return { 'Authorization': `Bearer ${token}` }
    }
    return {}
  }, [token])

  const login = useCallback(async (data: UserLogin): Promise<{ success: boolean; message: string }> => {
    try {
      const response = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
      })

      const result = (await response.json()) as UserResponse
      
      if (response.ok && result.token && result.user) {
        setToken(result.token)
        setUser(result.user)
        localStorage.setItem(TOKEN_KEY, result.token)
        localStorage.setItem(USER_KEY, JSON.stringify(result.user))
        return { success: true, message: result.message }
      }
      
      return { success: false, message: result.message || 'Login failed' }
    } catch (error) {
      return { success: false, message: 'Network error occurred' }
    }
  }, [])

  const register = useCallback(async (data: UserRegister): Promise<{ success: boolean; message: string }> => {
    try {
      const headers: Record<string, string> = { 'Content-Type': 'application/json' }
      if (token) {
        headers['Authorization'] = `Bearer ${token}`
      }
      
      const response = await fetch('/api/auth/register', {
        method: 'POST',
        headers,
        body: JSON.stringify(data)
      })

      const result = (await response.json()) as UserResponse
      
      return { 
        success: response.ok, 
        message: result.message || (response.ok ? 'Registration successful' : 'Registration failed') 
      }
    } catch (error) {
      return { success: false, message: 'Network error occurred' }
    }
  }, [token])

  const logout = useCallback(() => {
    setToken(null)
    setUser(null)
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
  }, [])

  const getCurrentUser = useCallback(async (): Promise<void> => {
    if (!token) return
    
    try {
      const response = await fetch('/api/auth/me', {
        headers: getAuthHeaders()
      })

      if (response.ok) {
        const result = (await response.json()) as UserResponse
        if (result.user) {
          setUser(result.user)
          localStorage.setItem(USER_KEY, JSON.stringify(result.user))
        }
      } else if (response.status === 401) {
        logout()
      }
    } catch {
      // Ignore errors
    }
  }, [token, getAuthHeaders, logout])

  const createShare = useCallback(async (data: ShareCreate): Promise<{ success: boolean; message: string; shareUrl?: string; token?: string }> => {
    try {
      const response = await fetch('/api/shares', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...getAuthHeaders()
        },
        body: JSON.stringify(data)
      })

      const result = (await response.json()) as ShareResponse
      
      if (response.ok) {
        return { 
          success: true, 
          message: result.message,
          shareUrl: result.share_url,
          token: result.token
        }
      }
      
      return { success: false, message: result.message || 'Failed to create share' }
    } catch (error) {
      return { success: false, message: 'Network error occurred' }
    }
  }, [getAuthHeaders])

  const revokeShare = useCallback(async (shareToken: string): Promise<{ success: boolean; message: string }> => {
    try {
      const response = await fetch(`/api/shares/${shareToken}`, {
        method: 'DELETE',
        headers: getAuthHeaders()
      })

      const result = (await response.json()) as ApiResponse
      
      return { success: response.ok, message: result.message || 'Operation completed' }
    } catch (error) {
      return { success: false, message: 'Network error occurred' }
    }
  }, [getAuthHeaders])

  const getAllShares = useCallback(async (): Promise<Share[]> => {
    try {
      const response = await fetch('/api/shares', {
        headers: getAuthHeaders()
      })

      if (response.ok) {
        return (await response.json()) as Share[]
      }
    } catch {
      // Ignore errors
    }
    return []
  }, [getAuthHeaders])

  const getProjectPermissions = useCallback(async (project: string): Promise<ProjectPermission[]> => {
    try {
      const response = await fetch(`/api/permissions/${project}`, {
        headers: getAuthHeaders()
      })

      if (response.ok) {
        return (await response.json()) as ProjectPermission[]
      }
    } catch {
      // Ignore errors
    }
    return []
  }, [getAuthHeaders])

  const grantPermission = useCallback(async (data: PermissionCreate): Promise<{ success: boolean; message: string }> => {
    try {
      const response = await fetch('/api/permissions', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...getAuthHeaders()
        },
        body: JSON.stringify(data)
      })

      const result = (await response.json()) as ApiResponse
      
      return { success: response.ok, message: result.message || 'Operation completed' }
    } catch (error) {
      return { success: false, message: 'Network error occurred' }
    }
  }, [getAuthHeaders])

  const revokePermission = useCallback(async (project: string, username: string): Promise<{ success: boolean; message: string }> => {
    try {
      const response = await fetch(`/api/permissions/${project}/${username}`, {
        method: 'DELETE',
        headers: getAuthHeaders()
      })

      const result = (await response.json()) as ApiResponse
      
      return { success: response.ok, message: result.message || 'Operation completed' }
    } catch (error) {
      return { success: false, message: 'Network error occurred' }
    }
  }, [getAuthHeaders])

  const getAllUsers = useCallback(async (): Promise<User[]> => {
    try {
      const response = await fetch('/api/users', {
        headers: getAuthHeaders()
      })

      if (response.ok) {
        return (await response.json()) as User[]
      }
    } catch {
      // Ignore errors
    }
    return []
  }, [getAuthHeaders])

  const value: AuthContextType = {
    user,
    token,
    isLoading,
    login,
    register,
    logout,
    getCurrentUser,
    createShare,
    revokeShare,
    getAllShares,
    getProjectPermissions,
    grantPermission,
    revokePermission,
    getAllUsers
  }

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextType {
  const context = useContext(AuthContext)
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}
