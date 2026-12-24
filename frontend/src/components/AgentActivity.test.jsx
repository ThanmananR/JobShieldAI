import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import AgentActivity from './AgentActivity'

describe('AgentActivity', () => {
  it('shows completed execution with an insufficient-evidence outcome', () => {
    render(<AgentActivity agents={[{ agent_name: 'Company Verification Agent', status: 'completed', stage: 'Insufficient Evidence',
      result: { summary: 'The company identity could not be independently confirmed.', findings: [] } }]} />)
    expect(screen.getByText('completed')).toBeInTheDocument()
    expect(screen.getByText('Insufficient Evidence')).toBeInTheDocument()
    expect(screen.getByText('The company identity could not be independently confirmed.')).toBeInTheDocument()
  })
})
