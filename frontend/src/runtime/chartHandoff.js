/**
 * Browser-only handoff for detached chart tabs.
 *
 * Each browser tab runs its own Pyodide worker with a private in-memory game
 * registry, so a tab opened from a chart link cannot see the game that the
 * original window created. Chart books are frozen when the game is created, so
 * the owning window can pass its already-rendered books to the detached tab
 * through the shared origin store instead of re-querying the engine.
 *
 * Server mode never imports this module at runtime: the HTTP transport serves
 * every tab from one process and keeps its existing expired-game behaviour.
 */
import { recallChartBook as recall, rememberChartBook as remember } from './gameLibrary'

export const rememberChartBook = remember
export const recallChartBook = recall
