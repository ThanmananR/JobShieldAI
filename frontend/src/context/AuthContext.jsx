import { createContext, useContext, useEffect, useState } from 'react'
import api from '../services/api'
const AuthContext = createContext(null)
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  useEffect(() => { if (localStorage.getItem('jobshield_token')) api.get('/auth/me').then(r => setUser(r.data)).catch(() => localStorage.removeItem('jobshield_token')).finally(() => setLoading(false)); else setLoading(false) }, [])
  async function signIn(path, values) { const { data } = await api.post(path, values); localStorage.setItem('jobshield_token', data.access_token); setUser(data.user); return data.user }
  function signOut() { localStorage.removeItem('jobshield_token'); setUser(null) }
  return <AuthContext.Provider value={{ user, loading, signIn, signOut }}>{children}</AuthContext.Provider>
}
export const useAuth = () => useContext(AuthContext)
