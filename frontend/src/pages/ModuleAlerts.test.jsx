import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Module from './Module'
import api from '../services/api'

vi.mock('../services/api', () => ({
  default: { get: vi.fn(), post: vi.fn() },
  messageFromError: error => error?.message || 'Request failed',
}))

const sampleAlerts = [
  { id: 1, investigation_id: 19, company_name: 'Amazon', job_title: 'SDE Intern', risk_score: 63,
    risk_category: 'high_risk', title: 'High risk recruitment investigation', company_or_job: 'Amazon',
    explanation: 'Review the candidate payment demand.', read: false, resolved: false,
    created_at: '2026-12-23T12:00:00Z', main_reasons: [{ label: 'Recruitment payment request', detail: 'An explicit payment demand was found.', evidence: 'Pay Rs. 500.' }] },
  { id: 2, investigation_id: 14, company_name: 'INVOLYNK', job_title: 'SDE Intern', risk_score: 55,
    risk_category: 'high_risk', title: 'Resolved alert', company_or_job: 'INVOLYNK', explanation: 'Resolved.', read: true,
    resolved: true, created_at: '2026-12-20T12:00:00Z', main_reasons: [] },
]

describe('Safety alerts', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    api.get.mockResolvedValue({ data: sampleAlerts })
    api.post.mockResolvedValue({ data: { read: true } })
  })

  it('separates active alerts from resolved history and persists read actions', async () => {
    render(<MemoryRouter><Module kind="alerts" /></MemoryRouter>)
    expect(await screen.findByText('Amazon')).toBeInTheDocument()
    expect(screen.queryByText('INVOLYNK')).not.toBeInTheDocument()
    expect(screen.getByText(/Pay Rs\. 500\./)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Resolved/ }))
    expect(await screen.findByText('INVOLYNK')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Active/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Mark as read' }))
    await waitFor(() => expect(api.post).toHaveBeenCalledWith('/investigations/alerts/1/read'))
  })
})
