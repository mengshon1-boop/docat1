import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../data-providers/AuthProvider'
import PageLayout from '../components/PageLayout'
import StyledForm from '../components/StyledForm'
import styles from '../style/pages/Login.module.css'

function Login(): React.JSX.Element {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [message, setMessage] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const { login, user } = useAuth()
  const navigate = useNavigate()

  if (user) {
    navigate('/')
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setIsLoading(true)
    setMessage('')

    const result = await login({ username, password })
    setIsLoading(false)

    if (result.success) {
      navigate('/')
    } else {
      setMessage(result.message)
    }
  }

  const handleLogin = async () => {
    setIsLoading(true)
    setMessage('')

    const result = await login({ username, password })
    setIsLoading(false)

    if (result.success) {
      navigate('/')
    } else {
      setMessage(result.message)
    }
  }

  return (
    <PageLayout title="Login | docat">
      <div className={styles.container}>
        <h1>Login</h1>
        <StyledForm>
          <div className={styles.formGroup}>
            <label htmlFor="username">Username</label>
            <input
              id="username"
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
              disabled={isLoading}
            />
          </div>
          <div className={styles.formGroup}>
            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              disabled={isLoading}
            />
          </div>
          {message ? <div className={styles.error}>{message}</div> : <></>}
          <button type="button" disabled={isLoading} onClick={handleLogin}>
            {isLoading ? 'Logging in...' : 'Login'}
          </button>
        </StyledForm>
        <div className={styles.info}>
          <p>
            <strong>Note:</strong> The first time docat starts, an admin user is created automatically. 
            You can set the admin password using the <code>DOCAT_ADMIN_PASSWORD</code> environment variable.
            Default password is 'admin' but should be changed immediately in production.
          </p>
        </div>
      </div>
    </PageLayout>
  )
}

export default Login
