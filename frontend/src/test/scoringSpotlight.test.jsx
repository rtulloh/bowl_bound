import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import ScoringSpotlight from '../components/ScoringSpotlight'

const event = { number: 3, play_number: 42, team: 'Alpha Tech', kind: 'touchdown', points: 6 }
const score = { home: 21, away: 14 }
const report = { description: 'TOUCHDOWN, Alpha Tech! The runner scores from 1 yard.' }

it('shows the latest committed scoring event with its engine score and description', () => {
  render(<ScoringSpotlight event={event} score={score} report={report} />)
  expect(screen.getByTestId('scoring-spotlight')).toHaveTextContent('SCORE! Alpha Tech 21–14')
  expect(screen.getByTestId('scoring-spotlight')).toHaveTextContent('TOUCHDOWN')
  expect(screen.getByTestId('scoring-spotlight')).toHaveTextContent(report.description)
})

it('labels every engine score kind without deriving points', () => {
  const kinds = [['field_goal', 3, 'FIELD GOAL'], ['safety', 2, 'SAFETY'], ['pat', 1, 'PAT'], ['two_point', 2, 'TWO-POINT'], ['conversion_return', 2, 'CONVERSION RETURN']]
  const { rerender } = render(<ScoringSpotlight event={event} score={score} report={report} />)
  for (const [kind, points, label] of kinds) {
    rerender(<ScoringSpotlight event={{ ...event, kind, points }} score={score} report={report} />)
    expect(screen.getByTestId('scoring-spotlight')).toHaveTextContent(label)
    expect(screen.getByTestId('scoring-spotlight')).toHaveTextContent(`+${points}`)
  }
})

it('renders nothing when the engine has not awarded a scoring event', () => {
  const { container } = render(<ScoringSpotlight event={null} score={score} report={report} />)
  expect(container).toBeEmptyDOMElement()
})

it('keeps a touchdown headline when the following PAT is the newest award', () => {
  const scores = [
    { ...event, number: 1, play_number: 42 },
    { ...event, number: 2, play_number: 43, kind: 'pat', points: 1 },
  ]
  render(<ScoringSpotlight event={scores.filter((item) => item.kind !== 'pat').at(-1)} score={score} report={report} />)
  expect(screen.getByTestId('scoring-spotlight')).toHaveTextContent('TOUCHDOWN +6')
  expect(screen.getByTestId('scoring-spotlight')).not.toHaveTextContent('PAT')
})

it('shows a two-point result rather than the preceding touchdown', () => {
  const twoPoint = { ...event, number: 4, play_number: 44, kind: 'two_point', points: 2 }
  render(<ScoringSpotlight event={twoPoint} score={score} report={{ description: 'Two-point conversion good.' }} />)
  expect(screen.getByTestId('scoring-spotlight')).toHaveTextContent('TWO-POINT +2')
  expect(screen.getByTestId('scoring-spotlight')).toHaveTextContent('Two-point conversion good.')
})

it('offers a dismiss control when dismissal is wired', () => {
  const onDismiss = vi.fn()
  render(<ScoringSpotlight event={event} score={score} report={report} onDismiss={onDismiss} />)
  fireEvent.click(screen.getByRole('button', { name: 'Dismiss scoring spotlight' }))
  expect(onDismiss).toHaveBeenCalledOnce()
})
