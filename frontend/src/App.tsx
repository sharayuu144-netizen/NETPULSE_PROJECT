import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'

type Profile = { id: number; username: string; role: 'admin' | 'viewer'; is_active: boolean }
type Device = { device_id: number; name: string; device_type: 'router' | 'switch' | 'server'; ip_address: string; status: 'online' | 'offline' }
type Analytics = {
  total_devices: number
  online_count: number
  offline_count: number
  counts_by_type_and_status: { device_type: string; status: string; count: number }[]
  total_alerts: number
  repeated_alert_devices: { device_id: number; name: string; alert_count: number }[]
  latest_alerts: { alert_id: number; device_id: number; name: string; message: string; timestamp: string }[]
}

let requestSequence = 0

function App() {
  const [token, setToken] = useState<string | null>(null)
  const [profile, setProfile] = useState<Profile | null>(null)
  const [fullDevices, setFullDevices] = useState<Device[]>([])
  const [devices, setDevices] = useState<Device[]>([])
  const [alerts, setAlerts] = useState<{ device_id: number; message: string; timestamp: string }[]>([])
  const [analytics, setAnalytics] = useState<Analytics | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [permissionError, setPermissionError] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  const [filterLoading, setFilterLoading] = useState(false)
  const [showAddDevice, setShowAddDevice] = useState(false)

  const clearSession = () => {
    setToken(null)
    setProfile(null)
    setFullDevices([])
    setDevices([])
    setAlerts([])
    setAnalytics(null)
  }

  const api = async (path: string, options: RequestInit = {}) => {
    const headers = new Headers(options.headers)
    headers.set('Content-Type', 'application/json')
    if (token) headers.set('Authorization', `Bearer ${token}`)
    const response = await fetch(`/api${path}`, { ...options, headers })
    if (response.status === 401) clearSession()
    if (response.status === 403) {
      setPermissionError('You do not have permission to perform that action.')
      throw new Error('Forbidden')
    }
    if (!response.ok) {
      const body = await response.json().catch(() => null)
      throw new Error(typeof body?.detail === 'string' ? body.detail : 'The request could not be completed.')
    }
    return response.status === 204 ? null : response.json()
  }

  useEffect(() => {
    if (!token) return
    const sequence = ++requestSequence
    void Promise.all([api('/devices'), api('/alerts'), api('/analytics/devices')])
      .then(([deviceData, alertData, analyticsData]) => {
        if (sequence !== requestSequence) return
        setFullDevices(deviceData)
        setDevices(deviceData)
        setAlerts(alertData)
        setAnalytics(analyticsData)
      })
      .catch((caught) => {
        if (caught instanceof Error && caught.message !== 'Forbidden') setError(caught.message)
      })
  }, [token])

  useEffect(() => {
    if (!token) return
    const sequence = ++requestSequence
    setFilterLoading(true)
    const params = new URLSearchParams()
    if (search.trim()) params.set('search', search.trim())
    if (statusFilter) params.set('status', statusFilter)
    if (typeFilter) params.set('device_type', typeFilter)
    const query = params.toString()
    void api(`/devices${query ? `?${query}` : ''}`)
      .then((deviceData) => {
        if (sequence !== requestSequence) return
        setDevices(deviceData)
      })
      .catch((caught) => {
        if (sequence !== requestSequence) return
        if (caught instanceof Error && caught.message !== 'Forbidden') setError(caught.message)
      })
      .finally(() => {
        if (sequence === requestSequence) setFilterLoading(false)
      })
  }, [token, search, statusFilter, typeFilter])

  const login = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setLoading(true)
    setError('')
    setPermissionError('')
    const form = new FormData(event.currentTarget)
    const username = String(form.get('username') || '')
    const password = String(form.get('password') || '')
    try {
      const loginResponse = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
      })
      if (!loginResponse.ok) throw new Error('Invalid username or password.')
      const loginData = await loginResponse.json()
      const profileResponse = await fetch('/api/auth/me', { headers: { Authorization: `Bearer ${loginData.access_token}` } })
      if (!profileResponse.ok) throw new Error('Unable to load your profile.')
      const profileData = await profileResponse.json()
      setToken(loginData.access_token)
      setProfile(profileData)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Unable to sign in.')
    } finally {
      setLoading(false)
    }
  }

  const addDevice = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setError('')
    const form = new FormData(event.currentTarget)
    try {
      await api('/devices', { method: 'POST', body: JSON.stringify({ name: form.get('name'), device_type: form.get('device_type'), ip_address: form.get('ip_address'), status: 'online' }) })
      event.currentTarget.reset()
      const data = await api('/devices')
      setFullDevices(data)
      setAnalytics(await api('/analytics/devices'))
      setShowAddDevice(false)
      const params = new URLSearchParams()
      if (search.trim()) params.set('search', search.trim())
      if (statusFilter) params.set('status', statusFilter)
      if (typeFilter) params.set('device_type', typeFilter)
      const query = params.toString()
      setDevices(await api(`/devices${query ? `?${query}` : ''}`))
    } catch (caught) {
      if (caught instanceof Error && caught.message !== 'Forbidden') setError(caught.message)
    }
  }

  const changeStatus = async (device: Device) => {
    setError('')
    try {
      await api(`/devices/${device.device_id}/status`, { method: 'PATCH', body: JSON.stringify({ status: device.status === 'online' ? 'offline' : 'online' }) })
      const nextStatus = device.status === 'online' ? 'offline' : 'online'
      setDevices((current) => current.map((item) => item.device_id === device.device_id ? { ...item, status: nextStatus } : item))
      setFullDevices((current) => current.map((item) => item.device_id === device.device_id ? { ...item, status: nextStatus } : item))
    } catch (caught) {
      if (caught instanceof Error && caught.message !== 'Forbidden') setError(caught.message)
    }
  }

  const clearFilters = () => {
    setSearch('')
    setStatusFilter('')
    setTypeFilter('')
  }

  const logout = () => {
    requestSequence += 1
    clearSession()
  }

  if (!profile) {
    return (
      <main className="login-shell">
        <section className="login-panel" aria-labelledby="login-title">
          <div className="brand-mark" aria-hidden="true"><span></span><span></span><span></span></div>
          <p className="eyebrow">Network Operations</p>
          <h1 id="login-title">NetPulse</h1>
          <p className="login-copy">Sign in to monitor the network.</p>
          <form onSubmit={login} className="login-form">
            <label htmlFor="username">Username</label>
            <input id="username" name="username" autoComplete="username" required />
            <label htmlFor="password">Password</label>
            <div className="password-field">
              <input id="password" name="password" type={showPassword ? 'text' : 'password'} autoComplete="current-password" required />
              <button type="button" onClick={() => setShowPassword((shown) => !shown)} aria-label={showPassword ? 'Hide password' : 'Show password'}>{showPassword ? 'Hide' : 'Show'}</button>
            </div>
            {error && <p className="form-error" role="alert">{error}</p>}
            <button className="primary-button" type="submit" disabled={loading}>{loading ? 'Signing in...' : 'Sign in'}</button>
          </form>
        </section>
      </main>
    )
  }

  return (
    <main className="dashboard">
      <header className="topbar">
        <div className="brand"><div className="brand-mark small" aria-hidden="true"><span></span><span></span><span></span></div><strong>NetPulse</strong></div>
        <div className="session"><span className="role-badge">{profile.role}</span><span>{profile.username}</span><button type="button" onClick={logout}>Logout</button></div>
      </header>
      <div className="content">
        <div className="page-heading"><div><p className="eyebrow">Operations overview</p><h1>Network inventory</h1></div><span className="live-indicator"><i></i> Live</span></div>
        {permissionError && <p className="permission-error" role="alert">{permissionError}</p>}
        {error && <p className="form-error" role="alert">{error}</p>}
        <section className="metrics" aria-label="Network metrics">
          <article><span>Devices</span><strong>{fullDevices.length}</strong></article>
          <article><span>Online</span><strong>{fullDevices.filter((device) => device.status === 'online').length}</strong></article>
          <article><span>Alerts</span><strong>{alerts.length}</strong></article>
        </section>
        {profile.role === 'admin' && (
          <div className="inventory-actions"><button type="button" className="primary-button" onClick={() => setShowAddDevice((shown) => !shown)}>{showAddDevice ? 'Close form' : 'Add Device'}</button></div>
        )}
        {profile.role === 'admin' && showAddDevice && (
          <section className="add-panel"><h2>Add device</h2><form onSubmit={addDevice}>
            <label>Name<input name="name" required maxLength={100} /></label>
            <label>Type<select name="device_type"><option value="router">Router</option><option value="switch">Switch</option><option value="server">Server</option></select></label>
            <label>IPv4 address<input name="ip_address" required /></label>
            <button className="primary-button" type="submit">Add device</button>
          </form></section>
        )}
        {analytics && (
          <section className="analytics-grid" aria-label="Device analytics">
            <article className="analytics-panel">
              <h2>Device distribution</h2>
              {analytics.counts_by_type_and_status.map((item) => <div className="analytics-row" key={`${item.device_type}-${item.status}`}><span>{item.device_type} / {item.status}</span><strong>{item.count}</strong></div>)}
            </article>
            <article className="analytics-panel">
              <h2>Repeated-alert devices</h2>
              {analytics.repeated_alert_devices.length ? analytics.repeated_alert_devices.map((item) => <div className="analytics-row" key={item.device_id}><span>{item.name}</span><strong>{item.alert_count} alerts</strong></div>) : <p>No repeated alerts</p>}
            </article>
            <article className="analytics-panel">
              <h2>Latest alerts</h2>
              {analytics.latest_alerts.length ? analytics.latest_alerts.map((item) => <div className="latest-alert" key={item.alert_id}><strong>{item.name}</strong><span>{item.message}</span></div>) : <p>No alerts</p>}
            </article>
          </section>
        )}
        <section className="table-panel">
          <div className="table-heading"><h2>Devices</h2><span>{devices.length} records</span></div>
          <div className="filter-bar">
            <label>Search<input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Name or IP address" /></label>
            <label>Status<select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}><option value="">All</option><option value="online">Online</option><option value="offline">Offline</option></select></label>
            <label>Device type<select value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)}><option value="">All</option><option value="router">Router</option><option value="switch">Switch</option><option value="server">Server</option></select></label>
            <button type="button" className="clear-button" onClick={clearFilters}>Clear Filters</button>
          </div>
          <div className="table-wrap"><table><thead><tr><th>Name</th><th>Type</th><th>Address</th><th>Status</th>{profile.role === 'admin' && <th>Action</th>}</tr></thead>
            <tbody>{filterLoading ? <tr><td colSpan={profile.role === 'admin' ? 5 : 4} className="empty-state">Loading devices...</td></tr> : devices.length === 0 ? <tr><td colSpan={profile.role === 'admin' ? 5 : 4} className="empty-state">No devices match the selected filters.</td></tr> : devices.map((device) => <tr key={device.device_id}><td>{device.name}</td><td>{device.device_type}</td><td><code>{device.ip_address}</code></td><td><span className={`status ${device.status}`}>{device.status}</span></td>{profile.role === 'admin' && <td><button className="status-button" type="button" onClick={() => changeStatus(device)}>{device.status === 'online' ? 'Set offline' : 'Set online'}</button></td>}</tr>)}</tbody>
          </table></div>
        </section>
      </div>
    </main>
  )
}

export default App
