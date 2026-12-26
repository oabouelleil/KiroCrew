/**
 * The way over to the default harness on the error rows of a chat that stays on another
 * one: the harness is gone, its sign-in failed, or its usage limit is reached.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { screen, waitFor } from '@testing-library/react'

import { api } from '../api/client'
import { resolveRenderer, type MessageRenderContext } from '../app-sdk/messageRenderers'
import { useChatPaneRenderers } from '../components/ChatPaneTranscript'
import { sseSlots } from '../store/dashboardSlice'
import type { ChatMessage, ChatSlot } from '../types'
import { createConnectedTestStore, renderWithProviders } from './helpers'

const STAYS = { harness: 'kas', default: 'claude' }
const MOVE = { name: 'Move this chat to Claude Code' }
const errorRow = (content: string, meta: Record<string, unknown>) =>
  ({ role: 'error', cls: '', content, meta }) as unknown as ChatMessage
const unavailable = (reason: string) =>
  errorRow('English fallback', { notice: 'chat_harness_unavailable', notice_args: { ...STAYS, reason } })

function Pane({ row }: { row: ChatMessage }) {
  const { renderers } = useChatPaneRenderers({
    slotKey: 's1',
    busyMode: 'split',
    crewmateTranscript: undefined,
    messages: [row],
    resume: { continuable: true, interrupted: true, continuing: false, onContinue: () => {} },
  })
  const ctx = {
    index: 0, messages: [row], running: false, key: 'k0', hideCardOwnedOAuth: false,
    autoDeniedIds: new Set<string>(), wrapper: (children) => children, row: (children) => children,
  } as MessageRenderContext
  return <>{resolveRenderer(row, renderers)?.render(row, ctx)}</>
}

function show(row: ChatMessage, slot: Partial<ChatSlot> = { stays_on: STAYS }) {
  const store = createConnectedTestStore()
  store.dispatch(sseSlots([{ key: 's1', messages: 2, running: false, ...slot } as ChatSlot]))
  renderWithProviders(<Pane row={row} />, { store })
}

beforeEach(() => {
  vi.spyOn(api, 'viewerOwnerOk').mockResolvedValue(true)
  vi.spyOn(api, 'viewerOwnerOnlyActions').mockResolvedValue(['chat_harness.move'])
})
afterEach(() => { vi.restoreAllMocks() })

describe('a chat whose own harness is gone', () => {
  it.each([
    ['not_installed', "Kiro Agent isn't installed here any more. Nothing was sent, and this chat's messages are all still here."],
    ['not_allowed', "Kiro Agent isn't allowed on this computer any more. Nothing was sent, and this chat's messages are all still here."],
  ])('offers the move and no Resume when it is %s', (reason, text) => {
    show(unavailable(reason))
    expect(screen.getByTestId('error-card')).toHaveTextContent(text)
    expect(screen.getByRole('button', MOVE)).toBeEnabled()
    expect(screen.getByTestId('harness-move')).toHaveTextContent('Its old messages go to your Claude Code sign-in.')
    expect(screen.queryByTestId('error-card-continue')).toBeNull()
  })

  it('asks for a restart, with Resume and no move, when it was installed too late', () => {
    show(unavailable('restart_required'))
    expect(screen.getByTestId('error-card')).toHaveTextContent(/Kiro Agent was installed after .+ started\. Restart .+, then try again\./)
    expect(screen.getByTestId('error-card-continue')).toBeInTheDocument()
    expect(screen.queryByTestId('harness-move')).toBeNull()
  })

  it('gives the reason instead of the button when other people wrote in the chat', () => {
    show(unavailable('not_installed'), { stays_on: { ...STAYS, blocked: 'people' } })
    expect(screen.queryByRole('button', MOVE)).toBeNull()
    expect(screen.getByTestId('harness-move')).toHaveTextContent('Start a new chat instead.')
  })

  it('offers a teammate nothing', async () => {
    vi.spyOn(api, 'viewerOwnerOk').mockResolvedValue(false)
    show(unavailable('not_installed'))
    await waitFor(() => expect(screen.queryByTestId('harness-move')).toBeNull())
    expect(screen.getByTestId('error-card')).toHaveTextContent("Kiro Agent isn't installed here any more.")
  })
})

describe('a failure that the default harness may not have', () => {
  it.each(['auth_required', 'kiro_cli_sign_in', 'sign_in_required'])('offers the move on a %s row', (kind) => {
    show(errorRow('The sign-in ran out.', { kind }))
    expect(screen.getByRole('button', MOVE)).toBeEnabled()
    expect(screen.getByTestId('harness-move')).toHaveTextContent('Its old messages then go to your Claude Code sign-in.')
  })

  it('offers the move below the wait on a usage-limit row', () => {
    show(errorRow("You've hit your session limit.", { kind: 'usage_limit', reset_at: '2096-10-02T09:46:40.000Z' }))
    const wait = screen.getByTestId('error-card-limit-continue')
    expect(wait.compareDocumentPosition(screen.getByRole('button', MOVE)) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.getByTestId('harness-move')).toHaveTextContent("Can't wait?")
  })

  it('leaves the card of a chat on the default harness as it is', () => {
    show(errorRow('The sign-in ran out.', { kind: 'sign_in_required' }), {})
    expect(screen.getByTestId('error-card')).toBeInTheDocument()
    expect(screen.queryByTestId('harness-move')).toBeNull()
  })
})
