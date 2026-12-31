import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import App from '../App'
import * as api from '../api'
import { view, report } from './fixtures'
import { waitForStartReady } from './startGame'

vi.mock('../api', () => ({ listTeams: vi.fn(), getRules: vi.fn(), newGame: vi.fn(), snap: vi.fn(), decide: vi.fn(), kick: vi.fn(), gameAction: vi.fn(), coachStep: vi.fn(), getGame: vi.fn(), loadGame: vi.fn(), saveGame: vi.fn() }))
beforeEach(() => {
  vi.resetAllMocks()
  api.listTeams.mockResolvedValue({ teams: [{ id: 'a', name: 'Alpha', season: 2007 }, { id: 'b', name: 'Beta', season: 2007 }] })
  api.getRules.mockResolvedValue({ season: 2007, game_type: 'regular', supported: true, summary: '2007 home-season rules govern this game.', details: [] })
  api.newGame.mockResolvedValue({ game_id: 'game', seed: 7, view: view() })
  api.snap.mockResolvedValue({ view: view(), report: report() })
})
async function start() {
  render(<App />)
  await waitForStartReady()
  fireEvent.change(screen.getByLabelText('Control mode'), { target: { value: 'manual' } })
  fireEvent.click(screen.getByTestId('start-game'))
  await screen.findByTestId('offense-play-1')
}
it.each(['offense', 'defense'])('submits when the second manual call is selected, %s first, and requires fresh calls', async (first) => {
  await start()
  const offense = screen.getByTestId('offense-play-1')
  const defense = screen.getByTestId('defense-play-a')
  fireEvent.click(first === 'offense' ? offense : defense)
  expect(api.snap).not.toHaveBeenCalled()
  fireEvent.click(first === 'offense' ? defense : offense)
  await waitFor(() => expect(api.snap).toHaveBeenCalledWith('game', '1', 'A'))
  await waitFor(() => expect(offense).toBeEnabled())
  expect(offense).toHaveAttribute('aria-pressed', 'false')
  expect(defense).toHaveAttribute('aria-pressed', 'false')
  expect(screen.queryByTestId('snap')).toBeNull()
  fireEvent.click(offense)
  expect(api.snap).toHaveBeenCalledTimes(1)
  fireEvent.click(defense)
  await waitFor(() => expect(api.snap).toHaveBeenCalledTimes(2))
})
it('keeps the latest result beside the play controls after a snap', async () => {
  await start()
  const offense = screen.getByTestId('offense-plays')
  const result = screen.getByTestId('result-empty')
  const playArea = screen.getByTestId('play-area')
  expect(screen.getByRole('region', { name: 'Latest play' })).toContainElement(result)
  expect(playArea.children[1]).toBe(screen.getByRole('region', { name: 'Latest play' }))
  expect(playArea.children[2]).toContainElement(screen.getByTestId('modifier-card'))
  expect(playArea).toHaveClass('lg:items-stretch')
  for (const column of playArea.children) expect(column).toHaveClass('border-slate-600')
  expect(playArea).toContainElement(offense)
  expect(playArea).toContainElement(screen.getByRole('region', { name: 'Play modifiers' }))
  expect(offense).not.toHaveClass('max-h-[10rem]', 'overflow-y-auto')
  expect(screen.getByTestId('modifier-card')).toHaveTextContent('GAME CONTROLS')
  expect(screen.getByTestId('modifier-card')).toHaveTextContent('Pace')
  expect(screen.getByTestId('modifier-card')).not.toHaveTextContent('Clock')

  fireEvent.click(screen.getByTestId('offense-play-1'))
  fireEvent.click(screen.getByTestId('defense-play-a'))
  const resolvedResult = await screen.findByTestId('result-panel')
  expect(screen.getByRole('region', { name: 'Latest play' })).toContainElement(resolvedResult)
  expect(screen.getByTestId('play-log')).toContainElement(resolvedResult)
  expect(screen.getByTestId('play-log')).toHaveClass('resize-y')
  expect(screen.getByTestId('modifier-card')).toContainElement(screen.getByRole('button', { name: 'Show complete history' }))
})
it('offers QB Sneak as an engine play and sends its selected ID to the API', async () => {
  const base = view()
  api.newGame.mockResolvedValue({
    game_id: 'game',
    seed: 7,
    view: view({
      actions: {
        ...base.actions,
        offense: [...base.actions.offense, { key: 'Q', label: 'QB Sneak' }],
      },
    }),
  })
  await start()

  const sneak = screen.getByTestId('offense-play-q')
  expect(sneak).toHaveTextContent('QQB Sneak')
  fireEvent.click(sneak)
  fireEvent.click(screen.getByTestId('defense-play-a'))

  await waitFor(() => expect(api.snap).toHaveBeenCalledWith('game', 'Q', 'A'))
})
it('serializes selection-triggered requests and blocks repeated input while resolving', async () => {
  let finish
  api.snap.mockImplementationOnce(() => new Promise((resolve) => { finish = resolve }))
  await start()
  fireEvent.click(screen.getByTestId('offense-play-1'))
  fireEvent.click(screen.getByTestId('defense-play-a'))
  expect(screen.getByTestId('offense-play-1')).toBeDisabled()
  fireEvent.click(screen.getByTestId('defense-play-a'))
  expect(api.snap).toHaveBeenCalledTimes(1)
  finish({ view: view(), report: report() })
  await waitFor(() => expect(screen.getByTestId('offense-play-1')).toBeEnabled())
})
it('allows a failed snap to be retried by choosing fresh calls without reusing a stale opponent', async () => {
  api.snap.mockRejectedValueOnce(new Error('Request failed'))
  await start()
  fireEvent.click(screen.getByTestId('offense-play-1'))
  fireEvent.click(screen.getByTestId('defense-play-a'))
  expect(await screen.findByRole('alert')).toHaveTextContent('Request failed')
  fireEvent.click(screen.getByTestId('defense-play-b'))
  expect(api.snap).toHaveBeenCalledTimes(1)
  fireEvent.click(screen.getByTestId('offense-play-2'))
  await waitFor(() => expect(api.snap).toHaveBeenLastCalledWith('game', '2', 'B'))
})
it('keeps game management in a collapsed header menu, supports keyboard dismissal and new-game setup', async () => {
  await start()
  const menu = screen.getByText('Game', { selector: 'summary' })
  expect(menu.closest('header')).not.toBeNull()
  expect(screen.getByTestId('new-drive')).not.toBeVisible()
  expect(screen.getByText('Save game')).not.toBeVisible()
  expect(screen.getByLabelText('Load saved game')).not.toBeVisible()
  expect(screen.queryByLabelText('Control mode')).toBeNull()
  fireEvent.click(menu)
  expect(screen.getByRole('button', { name: 'Save game' })).toBeVisible()
  expect(screen.getByLabelText('Load saved game')).toBeVisible()
  fireEvent.keyDown(menu, { key: 'Escape' })
  expect(menu.parentElement).not.toHaveAttribute('open')
  expect(menu).toHaveFocus()
  fireEvent.click(menu)
  fireEvent.click(screen.getByTestId('new-drive'))
  expect(await waitForStartReady()).toBeInTheDocument()
  expect(screen.getByLabelText('Control mode')).toBeInTheDocument()
})

it('places offered punt, field-goal and kneel controls in the offensive play panel without adding Sneak', async () => {
  api.newGame.mockResolvedValue({ game_id: 'game', seed: 7, view: view({
    actions: { ...view().actions, special: [{ key: 'punt', label: 'Punt' }, { key: 'field_goal', label: 'Field goal' }] },
    game_actions: [{ key: 'kneel', label: 'Kneel' }],
  }) })
  api.kick.mockResolvedValue({ view: view(), report: report() })
  await start()
  const offense = screen.getByTestId('offense-plays')
  expect(offense).toContainElement(screen.getByTestId('special-play-punt'))
  expect(offense).toContainElement(screen.getByTestId('special-play-field_goal'))
  expect(offense).toContainElement(screen.getByTestId('game-play-kneel'))
  expect(screen.getByTestId('special-play-punt')).toHaveTextContent('PPunt')
  expect(screen.getByTestId('special-play-field_goal')).toHaveTextContent('FFG')
  expect(screen.getByTestId('special-play-field_goal')).toHaveAccessibleName('F: Field goal')
  expect(screen.getByTestId('special-play-field_goal')).toHaveAttribute('title', 'Field goal')
  expect(screen.getByTestId('game-play-kneel')).toHaveTextContent('KKneel')
  expect(screen.queryByTestId('special-plays')).toBeNull()
  expect(screen.queryByTestId('game-plays')).toBeNull()
  expect(screen.queryByRole('button', { name: /Sneak/ })).toBeNull()
  fireEvent.click(screen.getByTestId('special-play-punt'))
  await waitFor(() => expect(api.kick).toHaveBeenCalledWith('game', 'punt'))
  expect(api.snap).not.toHaveBeenCalled()
})

it('executes the offered kneel directly from the play panel, without another selection', async () => {
  api.newGame.mockResolvedValue({ game_id: 'game', seed: 7, view: view({ game_actions: [{ key: 'kneel', label: 'Kneel' }] }) })
  api.gameAction.mockResolvedValue({ view: view(), report: report() })
  await start()
  fireEvent.click(screen.getByTestId('game-play-kneel'))
  await waitFor(() => expect(api.gameAction).toHaveBeenCalledWith('game', 'kneel'))
  expect(api.snap).not.toHaveBeenCalled()
})

it('executes an offered elected safety from the play panel', async () => {
  api.newGame.mockResolvedValue({ game_id: 'game', seed: 7, view: view({
    game_actions: [{ key: 'elect_safety', label: 'Elect a safety' }],
  }) })
  api.gameAction.mockResolvedValue({ view: view(), report: report() })
  await start()
  const action = screen.getByTestId('game-play-elect_safety')
  expect(action).toHaveTextContent('ESElect a safety')
  fireEvent.click(action)
  await waitFor(() => expect(api.gameAction).toHaveBeenCalledWith('game', 'elect_safety'))
})

it('defaults to human home/computer away while keeping two-sided manual play last', async () => {
  render(<App />)
  await waitForStartReady()
  const modes = screen.getByLabelText('Control mode')
  expect(Array.from(modes.options, (option) => option.value)).toEqual(['home', 'away', 'manual'])
  expect(modes).toHaveValue('home')
})

it('groups an immediate clock decision separately from the persistent pace preference', async () => {
  api.newGame.mockResolvedValue({ game_id: 'game', seed: 7, view: view({ phase: 'clock_choice', clock_optional: true,
    pending: { choices: [
      { id: 'clock:timeout:home', label: 'Home timeout', enabled: true },
      { id: 'clock:spike', label: 'Spike', enabled: true },
    ] },
    clock_modifiers: [
      { id: 'clock:timeout:home', label: 'Home timeout', enabled: true },
      { id: 'clock:spike', label: 'Spike', enabled: true },
    ],
  }) })
  api.decide.mockResolvedValue({ view: view() })
  await start()
  const row = screen.getByRole('region', { name: 'Play modifiers' })
  expect(row).toHaveTextContent('Pace')
  expect(row).toHaveTextContent('Clock')
  expect(row).toContainElement(screen.getByRole('checkbox', { name: 'Enable/Disable Hurry-Up' }))
  expect(row).toContainElement(screen.getByRole('radio', { name: 'Home timeout' }))
  expect(row).toContainElement(screen.getByRole('radio', { name: 'Spike' }))
  expect(screen.queryByRole('button', { name: 'OOB' })).toBeNull()
  fireEvent.click(screen.getByRole('radio', { name: 'Home timeout' }))
  await waitFor(() => expect(api.decide).toHaveBeenCalledWith('game', 'clock:timeout:home'))
  expect(screen.queryByRole('button', { name: 'Timeout' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Spike', exact: true })).toBeNull()
})

it('hides modifiers that the engine has not offered', async () => {
  await start()
  expect(screen.queryByRole('button', { name: 'Timeout', exact: true })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Spike', exact: true })).toBeNull()
  expect(screen.queryByRole('button', { name: 'OOB', exact: true })).toBeNull()
  expect(screen.queryByRole('button', { name: 'IB', exact: true })).toBeNull()
  expect(api.decide).not.toHaveBeenCalled()
  expect(api.gameAction).not.toHaveBeenCalled()
})

it('uses the engine-provided defense name instead of deriving it from possession', async () => {
  api.newGame.mockResolvedValue({ game_id: 'game', seed: 7, view: view({
    defense_name: 'Engine Supplied Defense',
    state: view().state,
  }) })
  await start()
  expect(screen.getByTestId('defense-plays')).toHaveTextContent('DEFENSE — Engine Supplied Defense')
})

it('submits offered OOB and IB declarations through engine action IDs', async () => {
  const boundsActions = [
    { key: 'bounds:oob', label: 'Declare out of bounds' },
    { key: 'bounds:ib', label: 'Declare in bounds' },
  ]
  const boundsModifiers = [
    { id: 'bounds:oob', label: 'Out of bounds', enabled: true },
    { id: 'bounds:ib', label: 'In bounds', enabled: true },
  ]
  const boundsView = (bounds_declaration) => view({
    bounds_declaration,
    game_actions: boundsActions,
    play_modifiers: boundsModifiers,
  })
  api.newGame.mockResolvedValue({ game_id: 'game', seed: 7, view: boundsView(null) })
  api.gameAction
    .mockResolvedValueOnce({ view: boundsView('out_of_bounds') })
    .mockResolvedValueOnce({ view: boundsView(null) })
  await start()

  const row = screen.getByRole('region', { name: 'Play modifiers' })
  const oob = screen.getByTestId('bounds-out_of_bounds')
  const ib = screen.getByTestId('bounds-in_bounds')
  expect(row).toContainElement(oob)
  expect(row).toContainElement(ib)
  expect(oob).toBeEnabled()
  expect(oob).toHaveAttribute('aria-pressed', 'false')
  expect(screen.queryByTestId('game-play-bounds:oob')).toBeNull()
  expect(screen.getByRole('group', { name: 'Next-play result instruction' })).toContainElement(oob)
  expect(screen.getByTestId('bounds-actions')).toHaveClass('grid', 'grid-cols-2')
  expect(oob).toHaveClass('px-2', 'py-1', 'text-xs')
  expect(ib).toHaveClass('px-2', 'py-1', 'text-xs')

  fireEvent.click(oob)
  await waitFor(() => expect(api.gameAction).toHaveBeenCalledWith('game', 'bounds:oob'))
  const selectedOob = screen.getByTestId('bounds-out_of_bounds')
  expect(selectedOob).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByTestId('bounds-status')).toHaveTextContent('Out of bounds selected')
  fireEvent.click(selectedOob)
  await waitFor(() => expect(api.gameAction).toHaveBeenLastCalledWith('game', 'bounds:oob'))
  expect(screen.getByTestId('bounds-out_of_bounds')).toHaveAttribute('aria-pressed', 'false')
  expect(screen.getByTestId('bounds-status')).toHaveTextContent('No bounds instruction selected')
  expect(api.snap).not.toHaveBeenCalled()
})

it('keeps engine-offered between-play timeouts in the same modifier row, not in play panels', async () => {
  api.newGame.mockResolvedValue({ game_id: 'game', seed: 7, view: view({
    game_actions: [{ key: 'timeout:home', label: 'Alpha timeout (3)' }],
  }) })
  api.gameAction.mockResolvedValue({ view: view() })
  await start()
  const timeout = screen.getByTestId('game-play-timeout:home')
  expect(screen.getByRole('region', { name: 'Play modifiers' })).toContainElement(timeout)
  expect(screen.getByTestId('offense-plays')).not.toContainElement(timeout)
  expect(screen.queryByRole('button', { name: 'Timeout', exact: true })).toBeNull()
  fireEvent.click(timeout)
  await waitFor(() => expect(api.gameAction).toHaveBeenCalledWith('game', 'timeout:home'))
  expect(screen.queryByRole('button', { name: 'Timeout', exact: true })).toBeNull()
})

it('shows the final score and team statistics when the game ends', async () => {
  api.newGame.mockResolvedValue({ game_id: 'game', seed: 7, view: view({
    phase: 'final', finished: true, score: { home: 13, away: 40 },
    statistics: { rows: [{ label: 'Total yards', home: 219, away: 361 }] },
  }) })
  render(<App />)
  fireEvent.click(await waitForStartReady())
  const final = await screen.findByRole('region', { name: 'Final' })
  expect(final).toHaveTextContent(/Alpha Tech.*13.*Beta State.*40/)
  expect(screen.getByRole('table')).toHaveTextContent(/Total yards.*219.*361/)
  expect(screen.queryByTestId('football-field')).toBeNull()
  expect(screen.queryByTestId('play-area')).toBeNull()
})
it('keeps the committed scoring play prominent while the automatic kickoff is next', async () => {
  api.snap.mockResolvedValue({
    view: view({
      score: { home: 7, away: 0 },
      log: [report({ number: 1, outcome: 'touchdown', description: 'TOUCHDOWN, Alpha Tech!', state_after: null })],
      scoring: [{ number: 1, play_number: 1, team: 'Alpha Tech', kind: 'touchdown', points: 6 }],
    }),
    report: report({ number: 2, called_play: 'Kickoff', resolved_play: 'Kickoff', description: 'Alpha Tech kickoff.' }),
  })
  await start()
  fireEvent.click(screen.getByTestId('offense-play-1'))
  fireEvent.click(screen.getByTestId('defense-play-a'))
  const spotlight = await screen.findByTestId('scoring-spotlight')
  expect(spotlight).toHaveTextContent('SCORE! Alpha Tech 7–0')
  expect(spotlight).toHaveTextContent('TOUCHDOWN +6')
  expect(spotlight).toHaveTextContent('TOUCHDOWN, Alpha Tech!')
  expect(spotlight).not.toHaveTextContent('Alpha Tech kickoff.')
  expect(screen.getByTestId('result-description')).toHaveTextContent('Alpha Tech kickoff.')
})

it('auto-dismisses the scoring spotlight once the next scrimmage possession begins', async () => {
  api.newGame.mockResolvedValue({
    game_id: 'game', seed: 7,
    view: view({
      phase: 'scrimmage',
      score: { home: 7, away: 0 },
      log: [report({ number: 1, outcome: 'touchdown', description: 'TOUCHDOWN, Alpha Tech!' })],
      scoring: [{ number: 1, play_number: 1, team: 'Alpha Tech', kind: 'touchdown', points: 6 }],
    }),
  })
  await start()
  expect(screen.queryByTestId('scoring-spotlight')).toBeNull()
})

it('keeps the scoring spotlight through a post-score clock choice', async () => {
  api.newGame.mockResolvedValue({
    game_id: 'game', seed: 7,
    view: view({
      phase: 'clock_choice',
      clock_optional: true,
      score: { home: 6, away: 0 },
      log: [report({ number: 1, outcome: 'touchdown', description: 'TOUCHDOWN, Alpha Tech!' })],
      scoring: [{ number: 1, play_number: 1, team: 'Alpha Tech', kind: 'touchdown', points: 6 }],
    }),
  })
  await start()
  expect(screen.getByTestId('scoring-spotlight')).toHaveTextContent('SCORE! Alpha Tech 6–0')
})

it('dismisses the scoring spotlight manually until another score arrives', async () => {
  const first = { number: 1, play_number: 1, team: 'Alpha Tech', kind: 'touchdown', points: 6 }
  const second = { number: 2, play_number: 3, team: 'Alpha Tech', kind: 'touchdown', points: 6 }
  api.snap
    .mockResolvedValueOnce({
      view: view({
        phase: 'kickoff', score: { home: 7, away: 0 },
        log: [report({ number: 1, outcome: 'touchdown', description: 'TOUCHDOWN, Alpha Tech!' })],
        scoring: [first],
      }),
      report: report({ number: 2, called_play: 'Kickoff', resolved_play: 'Kickoff' }),
    })
    .mockResolvedValueOnce({
      view: view({
        phase: 'kickoff', score: { home: 13, away: 0 },
        log: [
          report({ number: 1, outcome: 'touchdown', description: 'TOUCHDOWN, Alpha Tech!' }),
          report({ number: 3, outcome: 'touchdown', description: 'TOUCHDOWN, Alpha Tech!' }),
        ],
        scoring: [first, second],
      }),
      report: report({ number: 4, called_play: 'Kickoff', resolved_play: 'Kickoff' }),
    })
  await start()
  fireEvent.click(screen.getByTestId('offense-play-1'))
  fireEvent.click(screen.getByTestId('defense-play-a'))
  expect(await screen.findByTestId('scoring-spotlight')).toHaveTextContent('SCORE! Alpha Tech 7–0')
  fireEvent.click(screen.getByRole('button', { name: 'Dismiss scoring spotlight' }))
  expect(screen.queryByTestId('scoring-spotlight')).toBeNull()
  fireEvent.click(screen.getByTestId('offense-play-1'))
  fireEvent.click(screen.getByTestId('defense-play-a'))
  expect(await screen.findByTestId('scoring-spotlight')).toHaveTextContent('SCORE! Alpha Tech 13–0')
})
