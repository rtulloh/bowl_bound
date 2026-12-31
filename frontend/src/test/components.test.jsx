import { render, screen, fireEvent } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import FootballField from '../components/FootballField'
import PlayLog from '../components/PlayLog'
import PlaySelector from '../components/PlaySelector'
import ResultPanel from '../components/ResultPanel'
import Scoreboard from '../components/Scoreboard'
import PenaltyChoices from '../components/PenaltyChoices'
import { report, stateView, view } from './fixtures'

describe('Scoreboard', () => {
  it('shows exactly the engine strings', () => {
    render(<Scoreboard view={view()} />)
    expect(screen.getByTestId('situation')).toHaveTextContent('1st and 10')
    expect(screen.getByTestId('spot')).toHaveTextContent('own 35')
    expect(screen.getByTestId('possession')).toHaveTextContent('Alpha Tech')
    expect(screen.getByTestId('home-name')).toHaveTextContent('Alpha Tech')
    expect(screen.getByTestId('away-name')).toHaveTextContent('Beta State')
  })
  it('shows engine status when there is no field state, not a premature Final', () => {
    render(<Scoreboard view={view({ state: null, status: 'Alpha Tech: choose a conversion.' })} />)
    expect(screen.getByTestId('situation')).toHaveTextContent('Alpha Tech: choose a conversion.')
  })
})

describe('FootballField', () => {
  it('places the ball and first-down marker at the engine coordinates', () => {
    render(<FootballField state={stateView()} home="Alpha Tech" away="Beta State" />)
    expect(screen.getByTestId('left-endzone')).toHaveTextContent('Alpha Tech')
    expect(screen.getByTestId('right-endzone')).toHaveTextContent('Beta State')
    expect(screen.getByTestId('left-endzone')).toHaveClass('bg-red-900')
    expect(screen.getByTestId('right-endzone')).toHaveClass('bg-blue-900')
    expect(screen.getByTestId('football-field')).toHaveAttribute('data-orientation', 'home-left')
    expect(parseFloat(screen.getByTestId('ball-marker').style.left)).toBeCloseTo(37.8, 6)
    expect(parseFloat(screen.getByTestId('first-down-marker').style.left)).toBeCloseTo(46.2, 6)
  })
  it('swaps end zones and mirrors engine coordinates when home is on the right', () => {
    render(<FootballField
      state={stateView({ home_on_left: false, attacking: 'left', ball_from_left: 65, first_down_from_left: 55 })}
      home="Alpha Tech" away="Beta State" />)
    expect(screen.getByTestId('football-field')).toHaveAttribute('data-orientation', 'home-right')
    expect(screen.getByTestId('left-endzone')).toHaveTextContent('Beta State')
    expect(screen.getByTestId('right-endzone')).toHaveTextContent('Alpha Tech')
    expect(screen.getByTestId('left-endzone')).toHaveClass('bg-blue-900')
    expect(screen.getByTestId('right-endzone')).toHaveClass('bg-red-900')
    expect(screen.getByTestId('ball-marker').style.transform).toBe('scaleX(-1)')
    expect(parseFloat(screen.getByTestId('ball-marker').style.left)).toBeCloseTo(63, 6)
    expect(parseFloat(screen.getByTestId('first-down-marker').style.left)).toBeCloseTo(54.6, 6)
  })
  it('animates ball and first-down marker movement', () => {
    render(<FootballField state={stateView()} home="A" away="B" />)
    expect(screen.getByTestId('ball-marker').style.transition).toContain('left 0.6s')
    expect(screen.getByTestId('first-down-marker').style.transition).toContain('left 0.6s')
  })
  it('flips the ball when the engine says the team attacks left', () => {
    render(<FootballField state={stateView({ attacking: 'left', ball_from_left: 35, first_down_from_left: 25 })} home="A" away="B" />)
    expect(screen.getByTestId('ball-marker').style.transform).toBe('scaleX(-1)')
    expect(parseFloat(screen.getByTestId('first-down-marker').style.left)).toBeCloseTo(29.4, 6)
  })
  it('shows the punt landing spot while the receiving team decides', () => {
    render(<FootballField state={stateView()} home="A" away="B" kickLanding={75} />)
    expect(parseFloat(screen.getByTestId('ball-marker').style.left)).toBeCloseTo(71.4, 6)
    expect(screen.queryByTestId('first-down-marker')).toBeNull()
  })
  it('moves the ball to an engine-owned pending catch spot', () => {
    // A pending interception hands the engine-computed catch coordinate; the field
    // draws it without recomputing football geometry.
    render(<FootballField state={stateView()} home="A" away="B" kickLanding={95} />)
    expect(parseFloat(screen.getByTestId('ball-marker').style.left)).toBeCloseTo(88.2, 6)
    expect(screen.queryByTestId('first-down-marker')).toBeNull()
  })
  it('renders an empty state when there is no field state', () => {
    render(<FootballField state={null} home="A" away="B" />)
    expect(screen.getByTestId('football-field-empty')).toBeInTheDocument()
  })
})

describe('PlaySelector', () => {
  const actions = view().actions.offense
  it('renders one button per engine action with its label', () => {
    render(<PlaySelector title="OFFENSE" prefix="offense" actions={actions} selected="" onSelect={() => {}} disabled={false} />)
    expect(screen.getAllByRole('button')).toHaveLength(3)
    expect(screen.getByTestId('offense-play-9')).toHaveTextContent('Drop Back')
    expect(screen.getByTestId('offense-play-grid')).toHaveClass('grid-cols-3', 'lg:grid-cols-4')
  })
  it('reports the chosen key and marks it selected', () => {
    const onSelect = vi.fn()
    render(<PlaySelector title="OFFENSE" prefix="offense" actions={actions} selected="2" onSelect={onSelect} disabled={false} />)
    fireEvent.click(screen.getByTestId('offense-play-1'))
    expect(onSelect).toHaveBeenCalledWith('1')
    expect(screen.getByTestId('offense-play-2').className).toContain('play-button-selected')
  })
  it('does nothing when disabled', () => {
    const onSelect = vi.fn()
    render(<PlaySelector title="OFFENSE" prefix="offense" actions={actions} selected="" onSelect={onSelect} disabled />)
    fireEvent.click(screen.getByTestId('offense-play-1'))
    expect(onSelect).not.toHaveBeenCalled()
  })
})

describe('ResultPanel', () => {
  it('prompts before any play', () => {
    render(<ResultPanel report={null} />)
    expect(screen.getByTestId('result-empty')).toBeInTheDocument()
  })
  it('shows the engine description and the real dice trace', () => {
    render(<ResultPanel report={report()} />)
    expect(screen.getByTestId('result-description')).toHaveTextContent('gain of 6 yards')
    expect(screen.getByText('Offense: Line Plunge · Defense: Formation A')).toBeVisible()
    expect(screen.getByText('1 + 2 + 3')).toBeVisible()
    expect(screen.getByTestId('trace')).toBeVisible()
    expect(screen.queryByText('Detailed dice and chart audit')).not.toBeInTheDocument()
    expect(screen.getByText(/OFF:15→"4"/)).toBeVisible()
    expect(screen.queryByTestId('unsupported-notice')).toBeNull()
    expect(screen.queryByTestId('resolved-play')).toBeNull()
  })
  it('pairs kickoff and return totals with the exact consulted cells', () => {
    const trace = [
      { section: 'kickoff', roll: { total: 20, faces: [2, 0, 0] }, cell: '61' },
      { section: 'kickoff_return', roll: { total: 15, faces: [1, 2, 3] }, cell: '21' },
    ]
    render(<ResultPanel report={report({ trace })} />)
    expect(screen.getByText('(KO:20→"61" | RT:15→"21")')).toBeVisible()
    expect(screen.queryByText('2 + 0 + 0 = 20')).toBeNull()
  })
  it('says honestly when a result is not supported yet', () => {
    render(<ResultPanel report={report({ supported: false, unsupported_reason: 'interception' })} />)
    expect(screen.getByTestId('unsupported-notice')).toHaveTextContent('Not yet supported: interception')
  })
  it('shows both the called and the resolved play for an option', () => {
    render(<ResultPanel report={report({ called_play: 'Option', resolved_play: 'Sprint Out' })} />)
    expect(screen.getByTestId('resolved-play')).toHaveTextContent('Called Option; resolved as Sprint Out')
  })
})

describe('PenaltyChoices', () => {
  const pending = {
    choices: [
      { id: 'accept', label: 'Accept penalty', enabled: true },
      { id: 'decline', label: 'Decline penalty', enabled: false, reason: 'This choice is unavailable' },
    ],
  }

  it('renders engine labels and forwards the selected choice id', () => {
    const onChoose = vi.fn()
    render(<PenaltyChoices pending={pending} onChoose={onChoose} />)

    fireEvent.click(screen.getByTestId('penalty-choice-accept'))

    expect(screen.getByTestId('penalty-choice-accept')).toHaveTextContent('Accept penalty')
    expect(onChoose).toHaveBeenCalledWith('accept')
  })

  it('disables unavailable choices and shows their engine reason', () => {
    render(<PenaltyChoices pending={pending} onChoose={() => {}} />)

    expect(screen.getByTestId('penalty-choice-decline')).toBeDisabled()
    expect(screen.getByTestId('penalty-choice-decline-reason')).toHaveTextContent('This choice is unavailable')
  })

    it('shows engine-provided pending ball context beside result choices', () => {
      const decision_context = 'Interception at Beta State own 45. Return it, take a touchback at the 20, or declare the pass incomplete.'
      render(<PenaltyChoices pending={{ ...pending, decision_context }} onChoose={() => {}} />)

      expect(screen.getByTestId('penalty-choices')).toHaveTextContent(decision_context)
      expect(screen.getByTestId('penalty-choice-accept')).toBeEnabled()
    })

  it('groups Razzle-Dazzle choices by play and rolled total', () => {
    const onChoose = vi.fn()
    render(<PenaltyChoices pending={{ chooser: 'Alpha Tech', choices: [
      { id: 'razzle:1:15', label: 'Play 1, total 15: 0', enabled: true, presentation: 'razzle_dazzle', presentation_row: 'Play 1', presentation_column: 'Total 15', presentation_value: '0' },
      { id: 'razzle:1:18', label: 'Play 1, total 18: 6', enabled: true, presentation: 'razzle_dazzle', presentation_row: 'Play 1', presentation_column: 'Total 18', presentation_value: '6' },
      { id: 'razzle:2:15', label: 'Play 2, total 15: 3', enabled: true, presentation: 'razzle_dazzle', presentation_row: 'Play 2', presentation_column: 'Total 15', presentation_value: '3' },
      { id: 'razzle:2:18', label: 'Play 2, total 18: BLACK', enabled: true, presentation: 'razzle_dazzle', presentation_row: 'Play 2', presentation_column: 'Total 18', presentation_value: 'BLACK' },
    ] }} onChoose={onChoose} />)

    const matrix = screen.getByRole('grid', { name: 'Razzle-Dazzle choices' })
    expect(matrix).toHaveTextContent('Play 1')
    expect(matrix).toHaveTextContent('Total 15')
    expect(matrix).toHaveTextContent('Total 18')
    const zero = screen.getByRole('button', { name: 'Play 1, total 15: 0' })
    fireEvent.click(zero)
    expect(onChoose).toHaveBeenCalledWith('razzle:1:15')
  })
})

describe('PlayLog', () => {
  it('renders nothing when empty and lists the engine descriptions otherwise', () => {
    const { container, rerender } = render(<PlayLog entries={[]} />)
    expect(container).toBeEmptyDOMElement()
    rerender(<PlayLog entries={[report(), report({ number: 2, description: 'second play' })]} />)
    expect(screen.getAllByTestId('log-entry')).toHaveLength(2)
    expect(screen.getAllByTestId('log-entry')[1]).toHaveTextContent('2. second play')
  })
})


it('shows engine-provided score values', () => {
  render(<Scoreboard view={view({ score: { home: 7, away: 6 } })} />)
  expect(screen.getByTestId('home-score')).toHaveTextContent('7')
  expect(screen.getByTestId('away-score')).toHaveTextContent('6')
})


it('does not invent a score when the view has no score', () => {
  render(<Scoreboard view={view({ score: null })} />)
  expect(screen.getByTestId('home-score')).toHaveTextContent('—')
  expect(screen.getByTestId('away-score')).toHaveTextContent('—')
})


it('uses named timeout fields from the engine view', () => {
  render(<Scoreboard view={view({
    clock: { quarter: 1, remaining: 900, quarter_label: 'Q1', label: '15:00', timeouts: [0, 0] },
    home_timeouts: 2,
    away_timeouts: 1,
  })} />)
  expect(screen.getByTestId('home-timeouts')).toHaveTextContent('2')
  expect(screen.getByTestId('away-timeouts')).toHaveTextContent('1')
})


it('does not reserve an empty panel for unavailable play groups', () => {
  const { container } = render(<PlaySelector title="OFFENSE" prefix="offense" actions={[]} selected="" onSelect={() => {}} disabled />)
  expect(container).toBeEmptyDOMElement()
})
