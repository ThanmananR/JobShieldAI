import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import Career from './Career'
import api from '../services/api'

vi.mock('../services/api', () => ({ default: { get: vi.fn(), post: vi.fn() }, messageFromError: error => error?.message || 'API unavailable' }))

const assessment = { id: 12, resume_id: 4, role_title: 'Backend Engineer', created_at: '2026-12-23T10:00:00Z',
  resume_analysis: { skills: ['python'], skills_by_category: [{ category: 'Programming languages', skills: [{ id: 'python', name: 'Python', source: 'Detected in resume text' }] }], experience_years_detected: null, strengths: ['Python in resume'], improvement_areas: [] },
  eligibility: { comparison_available: false, result: 'insufficient_job_requirements', matched_criteria: [], missing_criteria: [], explanation: 'No job requirements were supplied.' },
  skill_gap: { comparison_available: false, existing_skills: [], missing_skills: [], roadmap: [] },
  interview_preparation: { technical_questions: ['Describe a Python project.'], hr_questions: ['Why this role?'], guidance: 'Use examples.' } }

describe('Career', () => {
  beforeEach(() => { vi.clearAllMocks(); api.get.mockResolvedValue({ data: [assessment] }) })
  it('loads saved history and states that missing requirements need a job description', async () => {
    render(<Career />)
    expect(await screen.findByRole('button', { name: /Backend Engineer/ })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Backend Engineer/ }))
    expect(await screen.findByText(/Missing requirements cannot be determined/)).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Resume analysis' })).toBeInTheDocument()
  })

  it('submits a resume and adds the persisted assessment to history', async () => {
    api.post.mockResolvedValue({ data: assessment })
    render(<Career />)
    await screen.findByText(/1 saved/)
    const file = new File(['resume text'], 'resume.pdf', { type: 'application/pdf' })
    fireEvent.change(screen.getByLabelText(/Resume/), { target: { files: [file] } })
    fireEvent.change(screen.getByLabelText('Target role'), { target: { value: 'Backend Engineer' } })
    fireEvent.click(screen.getByRole('button', { name: /Analyze career fit/ }))
    await waitFor(() => expect(api.post).toHaveBeenCalledWith('/career/analyze', expect.any(FormData), expect.any(Object)))
    expect(await screen.findByText('Selected file: resume.pdf')).toBeInTheDocument()
  })
})
