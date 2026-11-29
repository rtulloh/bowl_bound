import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'
import { selectTeams } from '../e2e/teamSetup.js'

test('a detached chart tab renders in the static build without a shared engine', async ({ context, page }) => {
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto('/dist-browser/')
  await page.getByLabel('Control mode').selectOption('manual')
  await selectTeams(page, '2007/cedar-valley', '2007/harbor-tech')
  await page.getByTestId('start-game').click()
  await page.getByTestId('penalty-choice-toss:kick').click()
  await page.getByTestId('special-play-kickoff').click()
  await expect(page.getByTestId('log-entry').first()).toBeVisible()

  await page.getByRole('button', { name: 'Charts', exact: true }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('table').first()).toBeVisible()
  const link = dialog.getByRole('link', { name: 'Open in new tab' })
  const href = await link.getAttribute('href')
  expect(href).toContain('charts=')

  // A second tab boots its own worker with an empty game registry, so it must
  // render from the handoff the owning window stored.
  const detached = await context.newPage()
  detached.on('pageerror', error => errors.push(error.message))
  await detached.goto(new URL(href, page.url()).href)
  await expect(detached.getByTestId('detached-charts')).toBeVisible()
  await expect(detached.getByRole('table').first()).toBeVisible()
  await expect(detached.getByRole('alert')).toHaveCount(0)
  await detached.getByRole('button', { name: 'Defense', exact: true }).click()
  await expect(detached.getByRole('table', { name: /Defense/ })).toBeVisible()
  await detached.close()
  expect(errors).toEqual([])
})

test('a static worker game resumes after reload and imports its export in a fresh context', async ({ browser, page }, testInfo) => {
  const apiRequests = []
  const errors = []
  const observe = (tab) => {
    tab.on('request', request => {
      if (new URL(request.url()).pathname.startsWith('/api/')) apiRequests.push(request.url())
    })
    tab.on('pageerror', error => errors.push(error.message))
  }
  observe(page)
  await page.goto('/dist-browser/')
  await page.getByLabel('Control mode').selectOption('manual')
  await selectTeams(page, '2007/cedar-valley', '2007/harbor-tech')
  await page.getByTestId('start-game').click()
  await page.getByTestId('penalty-choice-toss:kick').click()
  await page.getByTestId('special-play-kickoff').click()
  await expect(page.getByTestId('log-entry').first()).toBeVisible()
  await expect(page.getByText('Game saved locally.', { exact: true })).toBeVisible()

  const clock = await page.getByTestId('game-clock').textContent()
  const summary = await page.getByTestId('log-entry').first().textContent()
  const expectCheckpoint = async (tab) => {
    await expect(tab.getByTestId('game-clock')).toHaveText(clock)
    await expect(tab.getByTestId('log-entry').first()).toHaveText(summary)
  }

  await page.reload()
  await page.locator('summary', { hasText: /^Saved games$/ }).click()
  await page.getByRole('button', { name: /^Resume / }).click()
  await expectCheckpoint(page)

  await page.getByText('Game', { selector: 'summary', exact: true }).click()
  const [download] = await Promise.all([
    page.waitForEvent('download'), page.getByRole('button', { name: 'Export game', exact: true }).click(),
  ])
  const bytes = await readFile(await download.path())
  const exported = JSON.parse(bytes)
  expect(exported).toMatchObject({ format: 'bowl-bound-browser-game', version: 1, humanSide: 'manual' })
  expect(typeof exported.checkpoint).toBe('string')

  const fresh = await browser.browserType().launch({
    channel: testInfo.project.use.channel,
    ...testInfo.project.use.launchOptions,
  })
  try {
    const restored = await fresh.newPage()
    observe(restored)
    await restored.goto(new URL('/dist-browser/', page.url()).href)
    await restored.getByLabel('Import saved game').setInputFiles({
      name: 'bowl-bound-save.json', mimeType: 'application/json', buffer: bytes,
    })
    await expectCheckpoint(restored)
    await expect(restored.getByText('Game saved locally.', { exact: true })).toBeVisible()
  } finally {
    await fresh.close()
  }
  expect(apiRequests).toEqual([])
  expect(errors).toEqual([])
})
