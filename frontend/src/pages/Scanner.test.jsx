import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import api from '../services/api'
import Scanner from './Scanner'

vi.mock('../services/api', () => ({ default: { post: vi.fn() }, messageFromError: error => error?.message || 'API unavailable' }))
describe('job scanner workflow', () => {
  beforeEach(() => vi.clearAllMocks())
  it('saves text and navigates to its database investigation report', async () => {
    api.post.mockResolvedValueOnce({ data: { id: 18 } }).mockResolvedValueOnce({ data: { id: 42 } })
    render(<MemoryRouter initialEntries={['/scanner']}><Routes><Route path="/scanner" element={<Scanner/>}/><Route path="/investigations/:id" element={<h1>Investigation report</h1>}/></Routes></MemoryRouter>)
    fireEvent.change(screen.getByLabelText(/Job description or recruiter message/), { target: { value: 'Company: Example Systems\nSalary: ₹25,000 per month' } })
    fireEvent.click(screen.getByRole('button', { name: /Save submission/ }))
    expect(await screen.findByRole('heading', { name: 'Investigation report' })).toBeInTheDocument()
    expect(api.post).toHaveBeenNthCalledWith(1, '/scanner/text', { content: 'Company: Example Systems\nSalary: ₹25,000 per month' })
    expect(api.post).toHaveBeenNthCalledWith(2, '/investigations/verification/18')
  })
})
