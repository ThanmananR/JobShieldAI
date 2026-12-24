import { createContext, useContext, useEffect, useMemo, useState } from 'react'

export const themes = [
  { id: 'midnight-burgundy', name: 'Midnight Burgundy', note: 'Burgundy · deep navy · teal' },
  { id: 'forest-green', name: 'Forest Green', note: 'Natural green · warm neutral · rose' },
  { id: 'natural-sunshine', name: 'Natural Sunshine', note: 'Soft white · sunlight · forest' },
  { id: 'premium-rose', name: 'Premium Rose', note: 'Premium pink · charcoal · cyan' },
  { id: 'deep-ocean', name: 'Deep Ocean', note: 'Deep navy · teal · sunlight' },
]

const ThemeContext = createContext(null)
export function ThemeProvider({ children }) {
  const [theme, setThemeState] = useState(() => {
    const saved = localStorage.getItem('jobshield_theme')
    return themes.some(option => option.id === saved) ? saved : themes[0].id
  })
  const setTheme = value => setThemeState(themes.some(option => option.id === value) ? value : themes[0].id)
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('jobshield_theme', theme)
  }, [theme])
  const value = useMemo(() => ({ theme, setTheme, themes }), [theme])
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
}
export function useTheme() {
  const value = useContext(ThemeContext)
  if (!value) throw new Error('useTheme must be used within ThemeProvider')
  return value
}
