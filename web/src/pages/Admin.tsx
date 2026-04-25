import React, { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../data-providers/AuthProvider'
import { useProjects } from '../data-providers/ProjectDataProvider'
import PageLayout from '../components/PageLayout'
import { Role, Share, ProjectPermission, User } from '../models/AuthModels'
import type { Project } from '../models/ProjectsResponse'
import styles from '../style/pages/Admin.module.css'

type TabType = 'users' | 'shares' | 'permissions'

function Admin(): React.JSX.Element {
  const [activeTab, setActiveTab] = useState<TabType>('users')
  const [users, setUsers] = useState<User[]>([])
  const [shares, setShares] = useState<Share[]>([])
  const [permissions, setPermissions] = useState<Record<string, ProjectPermission[]>>({})
  const [isLoading, setIsLoading] = useState(true)
  
  const [newUsername, setNewUsername] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [newRole, setNewRole] = useState<Role>(Role.VISITOR)
  const [registerMessage, setRegisterMessage] = useState('')
  
  const [shareProject, setShareProject] = useState('')
  const [shareVersion, setShareVersion] = useState('')
  const [shareExpiresDays, setShareExpiresDays] = useState('')
  const [shareMessage, setShareMessage] = useState('')
  const [createdShareUrl, setCreatedShareUrl] = useState('')
  
  const [permProject, setPermProject] = useState('')
  const [permUsername, setPermUsername] = useState('')
  const [permRole, setPermRole] = useState<Role>(Role.EDITOR)
  const [permMessage, setPermMessage] = useState('')

  const { user, register, createShare, revokeShare, getAllShares, getProjectPermissions, grantPermission, revokePermission, getAllUsers } = useAuth()
  const projectData = useProjects()
  const projects: Project[] = projectData.projects || []
  const navigate = useNavigate()

  useEffect(() => {
    if (!user) {
      navigate('/login')
      return
    }
    if (user.role !== Role.ADMIN) {
      navigate('/')
      return
    }
    loadData()
  }, [user, navigate])

  const loadData = async () => {
    setIsLoading(true)
    const [usersData, sharesData] = await Promise.all([
      getAllUsers(),
      getAllShares()
    ])
    setUsers(usersData)
    setShares(sharesData)
    
    const permMap: Record<string, ProjectPermission[]> = {}
    for (const project of projects) {
      const perms = await getProjectPermissions(project.name)
      if (perms.length > 0) {
        permMap[project.name] = perms
      }
    }
    setPermissions(permMap)
    setIsLoading(false)
  }

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault()
    setRegisterMessage('')
    
    const result = await register({
      username: newUsername,
      password: newPassword,
      role: newRole
    })
    
    setRegisterMessage(result.message)
    if (result.success) {
      setNewUsername('')
      setNewPassword('')
      setNewRole(Role.VISITOR)
      loadData()
    }
  }

  const handleCreateShare = async (e: React.FormEvent) => {
    e.preventDefault()
    setShareMessage('')
    setCreatedShareUrl('')
    
    const result = await createShare({
      project: shareProject,
      version: shareVersion || undefined,
      expires_days: shareExpiresDays ? parseInt(shareExpiresDays) : undefined
    })
    
    setShareMessage(result.message)
    if (result.success && result.shareUrl) {
      setCreatedShareUrl(result.shareUrl)
      setShareProject('')
      setShareVersion('')
      setShareExpiresDays('')
      loadData()
    }
  }

  const handleRevokeShare = async (token: string) => {
    const result = await revokeShare(token)
    if (result.success) {
      loadData()
    }
  }

  const handleGrantPermission = async (e: React.FormEvent) => {
    e.preventDefault()
    setPermMessage('')
    
    const result = await grantPermission({
      project: permProject,
      username: permUsername,
      role: permRole
    })
    
    setPermMessage(result.message)
    if (result.success) {
      setPermProject('')
      setPermUsername('')
      setPermRole(Role.EDITOR)
      loadData()
    }
  }

  const handleRevokePermission = async (project: string, username: string) => {
    const result = await revokePermission(project, username)
    if (result.success) {
      loadData()
    }
  }

  const getRoleBadgeClass = (role: Role) => {
    switch (role) {
      case Role.ADMIN:
        return styles.badgeAdmin
      case Role.EDITOR:
        return styles.badgeEditor
      case Role.VISITOR:
        return styles.badgeVisitor
      default:
        return styles.badgeVisitor
    }
  }

  const formatDate = (dateStr: string) => {
    return new Date(dateStr).toLocaleString()
  }

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text)
  }

  return (
    <PageLayout title="Admin | docat">
      <div className={styles.container}>
        <h1>Admin Panel</h1>
        
        <div className={styles.tabs}>
          <button 
            className={`${styles.tab} ${activeTab === 'users' ? styles.active : ''}`}
            onClick={() => setActiveTab('users')}
          >
            Users
          </button>
          <button 
            className={`${styles.tab} ${activeTab === 'shares' ? styles.active : ''}`}
            onClick={() => setActiveTab('shares')}
          >
            Shares
          </button>
          <button 
            className={`${styles.tab} ${activeTab === 'permissions' ? styles.active : ''}`}
            onClick={() => setActiveTab('permissions')}
          >
            Permissions
          </button>
        </div>

        {isLoading ? (
          <div className={styles.loading}>Loading...</div>
        ) : (
          <>
            {activeTab === 'users' && (
              <div className={styles.tabContent}>
                <div className={styles.section}>
                  <h2>Create New User</h2>
                  <form onSubmit={handleRegister} className={styles.form}>
                    <div className={styles.formRow}>
                      <div className={styles.formGroup}>
                        <label>Username</label>
                        <input
                          type="text"
                          value={newUsername}
                          onChange={(e) => setNewUsername(e.target.value)}
                          required
                        />
                      </div>
                      <div className={styles.formGroup}>
                        <label>Password</label>
                        <input
                          type="password"
                          value={newPassword}
                          onChange={(e) => setNewPassword(e.target.value)}
                          required
                        />
                      </div>
                      <div className={styles.formGroup}>
                        <label>Role</label>
                        <select 
                          value={newRole}
                          onChange={(e) => setNewRole(e.target.value as Role)}
                        >
                          <option value={Role.VISITOR}>Visitor</option>
                          <option value={Role.EDITOR}>Editor</option>
                          <option value={Role.ADMIN}>Admin</option>
                        </select>
                      </div>
                    </div>
                    {registerMessage && <div className={styles.message}>{registerMessage}</div>}
                    <button type="submit" className={styles.primaryButton}>
                      Create User
                    </button>
                  </form>
                </div>

                <div className={styles.section}>
                  <h2>Existing Users</h2>
                  <div className={styles.tableContainer}>
                    <table className={styles.table}>
                      <thead>
                        <tr>
                          <th>Username</th>
                          <th>Role</th>
                          <th>Created At</th>
                        </tr>
                      </thead>
                      <tbody>
                        {users.map((u) => (
                          <tr key={u.username}>
                            <td>{u.username}</td>
                            <td>
                              <span className={`${styles.badge} ${getRoleBadgeClass(u.role)}`}>
                                {u.role}
                              </span>
                            </td>
                            <td>{u.created_at ? formatDate(u.created_at) : '-'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            )}

            {activeTab === 'shares' && (
              <div className={styles.tabContent}>
                <div className={styles.section}>
                  <h2>Create Share Link</h2>
                  <form onSubmit={handleCreateShare} className={styles.form}>
                    <div className={styles.formRow}>
                      <div className={styles.formGroup}>
                        <label>Project</label>
                        <select 
                          value={shareProject}
                          onChange={(e) => setShareProject(e.target.value)}
                          required
                        >
                          <option value="">Select Project</option>
                          {projects.map((p: Project) => (
                            <option key={p.name} value={p.name}>{p.name}</option>
                          ))}
                        </select>
                      </div>
                      <div className={styles.formGroup}>
                        <label>Version (optional)</label>
                        <input
                          type="text"
                          value={shareVersion}
                          onChange={(e) => setShareVersion(e.target.value)}
                          placeholder="e.g., 1.0.0"
                        />
                      </div>
                      <div className={styles.formGroup}>
                        <label>Expires in (days, optional)</label>
                        <input
                          type="number"
                          value={shareExpiresDays}
                          onChange={(e) => setShareExpiresDays(e.target.value)}
                          placeholder="e.g., 7"
                          min="1"
                        />
                      </div>
                    </div>
                    {shareMessage && <div className={styles.message}>{shareMessage}</div>}
                    {createdShareUrl && (
                      <div className={styles.shareUrl}>
                        <span>Share URL: </span>
                        <code>{createdShareUrl}</code>
                        <button 
                          type="button" 
                          className={styles.copyButton}
                          onClick={() => copyToClipboard(createdShareUrl)}
                        >
                          Copy
                        </button>
                      </div>
                    )}
                    <button type="submit" className={styles.primaryButton}>
                      Create Share Link
                    </button>
                  </form>
                </div>

                <div className={styles.section}>
                  <h2>Active Shares</h2>
                  {shares.length === 0 ? (
                    <p className={styles.empty}>No active shares found.</p>
                  ) : (
                    <div className={styles.tableContainer}>
                      <table className={styles.table}>
                        <thead>
                          <tr>
                            <th>Project</th>
                            <th>Version</th>
                            <th>Created By</th>
                            <th>Created At</th>
                            <th>Expires At</th>
                            <th>Status</th>
                            <th>Actions</th>
                          </tr>
                        </thead>
                        <tbody>
                          {shares.map((s) => (
                            <tr key={s.token}>
                              <td>{s.project}</td>
                              <td>{s.version || '-'}</td>
                              <td>{s.created_by}</td>
                              <td>{formatDate(s.created_at)}</td>
                              <td>{s.expires_at ? formatDate(s.expires_at) : 'Never'}</td>
                              <td>
                                <span className={`${styles.badge} ${s.is_active ? styles.badgeActive : styles.badgeInactive}`}>
                                  {s.is_active ? 'Active' : 'Revoked'}
                                </span>
                              </td>
                              <td>
                                {s.is_active && (
                                  <button 
                                    className={styles.dangerButton}
                                    onClick={() => handleRevokeShare(s.token)}
                                  >
                                    Revoke
                                  </button>
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              </div>
            )}

            {activeTab === 'permissions' && (
              <div className={styles.tabContent}>
                <div className={styles.section}>
                  <h2>Grant Permission</h2>
                  <form onSubmit={handleGrantPermission} className={styles.form}>
                    <div className={styles.formRow}>
                      <div className={styles.formGroup}>
                        <label>Project</label>
                        <select 
                          value={permProject}
                          onChange={(e) => setPermProject(e.target.value)}
                          required
                        >
                          <option value="">Select Project</option>
                          {projects.map((p: Project) => (
                            <option key={p.name} value={p.name}>{p.name}</option>
                          ))}
                        </select>
                      </div>
                      <div className={styles.formGroup}>
                        <label>Username</label>
                        <input
                          type="text"
                          value={permUsername}
                          onChange={(e) => setPermUsername(e.target.value)}
                          required
                        />
                      </div>
                      <div className={styles.formGroup}>
                        <label>Role</label>
                        <select 
                          value={permRole}
                          onChange={(e) => setPermRole(e.target.value as Role)}
                        >
                          <option value={Role.VISITOR}>Visitor</option>
                          <option value={Role.EDITOR}>Editor</option>
                        </select>
                      </div>
                    </div>
                    {permMessage && <div className={styles.message}>{permMessage}</div>}
                    <button type="submit" className={styles.primaryButton}>
                      Grant Permission
                    </button>
                  </form>
                </div>

                <div className={styles.section}>
                  <h2>Project Permissions</h2>
                  {Object.keys(permissions).length === 0 ? (
                    <p className={styles.empty}>No project permissions configured.</p>
                  ) : (
                    <div className={styles.permissionsList}>
                      {Object.entries(permissions).map(([project, perms]) => (
                        <div key={project} className={styles.projectPermissions}>
                          <h3>{project}</h3>
                          <div className={styles.tableContainer}>
                            <table className={styles.table}>
                              <thead>
                                <tr>
                                  <th>User</th>
                                  <th>Role</th>
                                  <th>Granted By</th>
                                  <th>Granted At</th>
                                  <th>Actions</th>
                                </tr>
                              </thead>
                              <tbody>
                                {perms.map((p) => (
                                  <tr key={`${project}-${p.user}`}>
                                    <td>{p.user}</td>
                                    <td>
                                      <span className={`${styles.badge} ${getRoleBadgeClass(p.role)}`}>
                                        {p.role}
                                      </span>
                                    </td>
                                    <td>{p.granted_by || '-'}</td>
                                    <td>{p.granted_at ? formatDate(p.granted_at) : '-'}</td>
                                    <td>
                                      <button 
                                        className={styles.dangerButton}
                                        onClick={() => handleRevokePermission(project, p.user)}
                                      >
                                        Revoke
                                      </button>
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </PageLayout>
  )
}

export default Admin
