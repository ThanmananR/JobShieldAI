import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, beforeEach } from 'vitest'
import { ThemeProvider, useTheme } from './ThemeContext'

function ThemeControl() {
  const { theme, setTheme, themes } = useTheme()
  return <><output>{theme}</output>{themes.map(item => <button key={item.id} onClick={() => setTheme(item.id)}>{item.name}</button>)}</>
}
describe('persistent premium themes', () => {
  beforeEach(() => localStorage.clear())
  it('applies a selection to the document and persists it', async () => {
    render(<ThemeProvider><ThemeControl/></ThemeProvider>)
    fireEvent.click(screen.getByRole('button', { name: 'Deep Ocean' }))
    expect(screen.getByText('deep-ocean')).toBeInTheDocument()
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe('deep-ocean'))
    expect(localStorage.getItem('jobshield_theme')).toBe('deep-ocean')
  })
  it('restores the selected theme for a later session', async () => {
    localStorage.setItem('jobshield_theme', 'forest-green')
    render(<ThemeProvider><ThemeControl/></ThemeProvider>)
    expect(screen.getByText('forest-green')).toBeInTheDocument()
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe('forest-green'))
  })
})
