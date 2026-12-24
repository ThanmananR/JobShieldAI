import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import MarkdownContent from './MarkdownContent'

describe('MarkdownContent', () => {
  it('renders basic formatting and only safe web links', () => {
    render(<MarkdownContent>{'# Finding\n- **Warning** with `evidence`\n[Source](https://example.com/a)'}</MarkdownContent>)
    expect(screen.getByRole('heading', { name: 'Finding' })).toBeInTheDocument()
    expect(screen.getByText('Warning').tagName).toBe('STRONG')
    expect(screen.getByRole('link', { name: 'Source' })).toHaveAttribute('href', 'https://example.com/a')
  })

  it('renders markup and unsafe link schemes as inert text', () => {
    const { container } = render(<MarkdownContent>{'<script>alert(1)</script> [click](javascript:alert(1))'}</MarkdownContent>)
    expect(container.querySelector('script')).toBeNull()
    expect(container.textContent).toContain('<script>alert(1)</script>')
    expect(screen.queryByRole('link')).toBeNull()
  })
})
