import { fireEvent, render, screen, within } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import App from '../App'
import * as api from '../api'
import PlayLog, { GamePlayLog } from '../components/PlayLog'
import { chartIdentity, report, view } from './fixtures'
import { waitForStartReady } from './startGame'

vi.mock('../api', () => ({
  listTeams: vi.fn(),
  getRules: vi.fn(),
  newGame: vi.fn(),
  snap: vi.fn(),
  decide: vi.fn(),
  kick: vi.fn(),
  gameAction: vi.fn(),
  coachStep: vi.fn(),
  getGame: vi.fn(),
  loadGame: vi.fn(),
  saveGame: vi.fn(),
}))

beforeEach(() => {
  vi.resetAllMocks()
  api.listTeams.mockResolvedValue({
    teams: [{ id: 'a', name: 'Alpha', season: 2007 }, { id: 'b', name: 'Beta', season: 2007 }],
  })
  api.getRules.mockResolvedValue({
    season: 2007,
    game_type: 'regular',
    supported: true,
    summary: '2007 home-season rules govern this game.',
    details: [],
  })
})

async function start(identity) {
  api.newGame.mockResolvedValue({
    game_id: 'game',
    seed: 7,
    view: view({ chart_identity: identity }),
  })
  render(<App />)
  await waitForStartReady()
  fireEvent.change(screen.getByLabelText('Control mode'), { target: { value: 'manual' } })
  fireEvent.click(screen.getByTestId('start-game'))
  await screen.findByTestId('offense-play-1')
}

it('shows a compact chart identity at game start and keeps it through checkpoints', async () => {
  const identity = chartIdentity()
  await start(identity)

  const compact = screen.getByTestId('chart-identity')
  expect(compact).toHaveTextContent('1984 Alpha Tech')
  expect(compact).toHaveTextContent('1972 Beta State')
  expect(compact).toHaveTextContent(identity.home.fingerprint.slice(0, 12))
  expect(compact).toHaveTextContent(identity.away.fingerprint.slice(0, 12))

  api.snap.mockResolvedValue({
    view: view({ chart_identity: identity, log: [report()] }),
    report: report(),
  })
  fireEvent.click(screen.getByTestId('offense-play-1'))
  fireEvent.click(screen.getByTestId('defense-play-a'))
  await screen.findByTestId('result-panel')

  expect(screen.getByTestId('chart-identity')).toBeVisible()
})

it('includes a copyable full identity header in compact and complete play history', async () => {
  const identity = chartIdentity()
  await start(identity)
  const played = report()
  api.snap.mockResolvedValue({
    view: view({ chart_identity: identity, log: [played] }),
    report: played,
  })
  fireEvent.click(screen.getByTestId('offense-play-1'))
  fireEvent.click(screen.getByTestId('defense-play-a'))
  await screen.findByTestId('result-panel')

  const compactLog = screen.getByTestId('play-log')
  expect(within(compactLog).getByTestId('play-log-identity')).toHaveTextContent(
    identity.home.team_id,
  )
  expect(within(compactLog).getByTestId('play-log-identity')).toHaveTextContent(
    identity.home.fingerprint,
  )
  expect(within(compactLog).getByTestId('play-log-identity')).toHaveTextContent(
    identity.away.fingerprint,
  )

  fireEvent.click(screen.getByRole('button', { name: 'Show complete history' }))
  const completeLog = screen.getByTestId('play-log')
  expect(within(completeLog).getByTestId('play-log-identity')).toHaveTextContent(
    identity.away.team_id,
  )
  expect(within(completeLog).getByTestId('play-log-identity')).toHaveTextContent(
    identity.away.fingerprint,
  )
})

it('renders the identity header in compact PlayLog and omits it when absent', () => {
  const identity = chartIdentity()
  const { rerender } = render(
    <PlayLog entries={[report()]} chartIdentity={identity} home="Alpha Tech" away="Beta State" />,
  )
  const log = screen.getByTestId('play-log')
  expect(within(log).getByTestId('play-log-identity')).toHaveTextContent(identity.home.team_id)
  expect(within(log).getByTestId('play-log-identity')).toHaveTextContent(identity.home.fingerprint)
  expect(within(log).getByTestId('play-log-identity')).toHaveTextContent(identity.away.fingerprint)

  rerender(<PlayLog entries={[report()]} />)
  expect(screen.queryByTestId('play-log-identity')).toBeNull()
})

it('includes the identity header height when sizing the compact latest-play panel', () => {
  const offset = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'offsetHeight')
  const client = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'clientHeight')
  const previousObserver = window.ResizeObserver
  window.ResizeObserver = class {
    observe() {}
    disconnect() {}
  }
  Object.defineProperty(HTMLElement.prototype, 'offsetHeight', {
    configurable: true,
    get() {
      if (this.dataset.testid === 'play-log-identity') return 40
      if (this.dataset.testid === 'log-entry') return 100
      if (this.dataset.testid === 'play-log') return 10
      return 0
    },
  })
  Object.defineProperty(HTMLElement.prototype, 'clientHeight', {
    configurable: true,
    get() {
      return this.dataset.testid === 'play-log' ? 6 : 0
    },
  })
  try {
    render(
      <GamePlayLog
        entries={[report()]}
        report={report()}
        chartIdentity={chartIdentity()}
        home="Alpha Tech"
        away="Beta State"
      />,
    )
    expect(screen.getByTestId('play-log').style.getPropertyValue('--latest-play-height')).toBe(
      '144px',
    )
  } finally {
    window.ResizeObserver = previousObserver
    if (offset) Object.defineProperty(HTMLElement.prototype, 'offsetHeight', offset)
    if (client) Object.defineProperty(HTMLElement.prototype, 'clientHeight', client)
  }
})
