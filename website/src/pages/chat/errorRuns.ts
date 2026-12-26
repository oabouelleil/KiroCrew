/**
 * errorRuns — draw a run of identical failures as ONE card.
 *
 * A chat whose agent keeps failing the same way writes one red row per attempt,
 * so nine failed starts stacked nine identical cards, every older one still
 * reading as live advice (#38910). A run of rows carrying the same notice
 * (`errorNoticeRunKey`: the token and its values) draws one card, on the run's
 * FIRST row, so the card keeps its place while later attempts land: it says how
 * many times it happened and when the newest did, and lists every attempt's
 * time when expanded. The later rows draw nothing. The card offers Resume only
 * when the run's newest row is the chat's newest error, as that row would.
 *
 * Two attempts are consecutive when nothing but the Resume press that re-ran
 * the first lies between them: its `inject` row continues the same turn (the
 * way `sessionStartFailureStreak` reads it too), so it folds into the run. Any
 * other row ends the run, a different failure included. A Resume press after
 * the run's newest row stays drawn, since its attempt has not failed yet.
 *
 * The automatic tries after a busy service draw one card too, and no count: a
 * failed try's row (`meta.busy_try`) continues the failure before it, whatever
 * either says. While a try left nothing but its recovery text and its quick
 * retries, the first card keeps its place and shows the newest try's row. Once
 * one left more, the card moves down below that.
 *
 * Pure over `messages`, keyed by row REFERENCE and built once per array
 * identity (weakMapMemoize), like editRuns.
 */
import { createSelector } from '@reduxjs/toolkit'
import { isRetryNotice } from '../../lib/retryNotice'
import type { ChatMessage } from '../../types'
import { errorNoticeRunKey } from './gatewayNotice'
import { isRecoveryInjection } from './groupDisplayItems'
import { resolveInjectCard } from './RecoveryCard'

export interface ErrorRunIndex {
  /** A run's first row → every row of the run, oldest first. Runs of two or more only. */
  attemptsByLead: Map<ChatMessage, readonly ChatMessage[]>
  /** A card that stands for automatic tries → the newest one's row, which it shows. */
  newestTryByLead: Map<ChatMessage, ChatMessage>
  /** The rows another row's card stands for, and the presses and quiet rows between: they draw nothing. */
  folded: Set<ChatMessage>
}

/** The `inject` row a Resume press lands as (RecoveryCard's `manual` kind). */
const isResumePress = (m: ChatMessage): boolean => m.role === 'inject' && resolveInjectCard(m)?.kind === 'manual'

function buildErrorRuns(messages: readonly ChatMessage[]): ErrorRunIndex {
  const index: ErrorRunIndex = { attemptsByLead: new Map(), newestTryByLead: new Map(), folded: new Set() }
  let run: { key: string; attempts: ChatMessage[]; presses: ChatMessage[] } | null = null
  for (const m of messages) {
    if (run && isResumePress(m)) { run.presses.push(m); continue }
    const key = errorNoticeRunKey(m)
    if (run && key !== null && run.key === key) {
      for (const press of run.presses) index.folded.add(press)
      run.presses = []
      run.attempts.push(m)
      index.folded.add(m)
      index.attemptsByLead.set(run.attempts[0], run.attempts)
      continue
    }
    run = key !== null ? { key, attempts: [m], presses: [] } : null
  }
  foldTries(messages, index)
  return index
}

function foldTries(messages: readonly ChatMessage[], index: ErrorRunIndex): void {
  let card: ChatMessage | null = null
  let between: ChatMessage[] = []
  for (const m of messages) {
    if (m.role !== 'error' || isRetryNotice(m)) { between.push(m); continue }
    if (card && m.meta?.busy_try) {
      if (between.every(row => isRetryNotice(row) || isRecoveryInjection(row))) {
        for (const row of [...between, m]) index.folded.add(row)
        index.newestTryByLead.set(card, m)
      } else {
        index.folded.add(card)
        card = m
      }
    } else if (!index.folded.has(m)) card = m
    between = []
  }
}

export const selectErrorRuns = createSelector([(messages: readonly ChatMessage[]) => messages], buildErrorRuns)
