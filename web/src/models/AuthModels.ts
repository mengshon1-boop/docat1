export enum Role {
  ADMIN = 'admin',
  EDITOR = 'editor',
  VISITOR = 'visitor'
}

export interface User {
  username: string
  role: Role
  created_at?: string
}

export interface UserLogin {
  username: string
  password: string
}

export interface UserRegister {
  username: string
  password: string
  role?: Role
}

export interface UserResponse {
  message: string
  user?: User
  token?: string
}

export interface Share {
  project: string
  version?: string
  token: string
  created_by: string
  created_at: string
  expires_at?: string
  is_active: boolean
}

export interface ShareCreate {
  project: string
  version?: string
  expires_days?: number
}

export interface ShareResponse {
  message: string
  share_url?: string
  token?: string
}

export interface ProjectPermission {
  user: string
  role: Role
  granted_by?: string
  granted_at?: string
}

export interface PermissionCreate {
  project: string
  username: string
  role: Role
}

export interface ApiResponse {
  message: string
}
