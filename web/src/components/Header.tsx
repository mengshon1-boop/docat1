import { useState, JSX } from 'react'
import { Link } from 'react-router-dom'

import { useAuth } from '../data-providers/AuthProvider'
import { useConfig } from '../data-providers/ConfigDataProvider'
import { Role } from '../models/AuthModels'

import docatLogo from '../assets/logo.png'
import styles from './../style/components/Header.module.css'


export default function Header(): JSX.Element {
  const defaultHeader = (
    <>
      <img alt="docat logo" src={docatLogo} />
      <h1>DOCAT</h1>
    </>
  )

  const [header, setHeader] = useState<JSX.Element>(defaultHeader)
  const config = useConfig()
  const { user, logout } = useAuth()

  // set custom header if found in config
  if (config.headerHTML != null && header === defaultHeader) {
    setHeader(<div dangerouslySetInnerHTML={{ __html: config.headerHTML }} />)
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

  return (
    <div className={styles.header}>
      <Link to="/" className={styles.logoLink}>{header}</Link>
      <div className={styles.nav}>
        {user ? (
          <>
            <div className={styles.userInfo}>
              <span className={styles.username}>{user.username}</span>
              <span className={`${styles.badge} ${getRoleBadgeClass(user.role)}`}>
                {user.role}
              </span>
            </div>
            {user.role === Role.ADMIN && (
              <Link to="/admin" className={styles.navLink}>
                Admin
              </Link>
            )}
            <button onClick={logout} className={styles.logoutButton}>
              Logout
            </button>
          </>
        ) : (
          <Link to="/login" className={styles.loginLink}>
            Login
          </Link>
        )}
      </div>
    </div>
  )
}
