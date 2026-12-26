import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, screen, waitFor } from '@testing-library/react'

import { api, ApiError } from '../api/client'
import { sseSlots } from '../store/dashboardSlice'
import { createConnectedTestStore, renderWithProviders } from '../test/helpers'
import type { ChatSlot } from '../types'
import HarnessMove from './HarnessMove'

const STAYS = { harness: 'kas', default: 'claude' }
const rowOf = (stays_on?: ChatSlot['stays_on']) =>
  ({ key: 's1', messages: 3, running: false, ...(stays_on && { stays_on }) }) as ChatSlot

function show(stays_on?: ChatSlot['stays_on'], place: Parameters<typeof HarnessMove>[0]['place'] = 'menu') {
  const store = createConnectedTestStore()
  store.dispatch(sseSlots([rowOf(stays_on)]))
  return renderWithProviders(<HarnessMove slot="s1" place={place} />, { store })
}

/** What the gateway's chat list says after the press. */
const answerWith = (stays_on: ChatSlot['stays_on']) => {
  vi.spyOn(api, 'chatHarnessMove').mockResolvedValue({ ok: true, moved: 1 })
  vi.spyOn(api, 'chatSlots').mockResolvedValue([rowOf(stays_on)])
}

const isOwner = (owner: boolean) => {
  vi.spyOn(api, 'viewerOwnerOk').mockResolvedValue(owner)
  vi.spyOn(api, 'viewerOwnerOnlyActions').mockResolvedValue(['chat_harness.move'])
}

beforeEach(() => isOwner(true))
afterEach(() => vi.restoreAllMocks())

describe('HarnessMove in a model menu', () => {
  it('names the harness, moves the chat, and takes the move back on the same button', async () => {
    answerWith({ ...STAYS, moving: true })
    show(STAYS)
    expect(screen.getByRole('status')).toHaveTextContent('Agent harness: Kiro Agent')
    expect(screen.getByTestId('harness-move')).toHaveTextContent('New chats run on Claude Code, which still reads old ones for titles, memory notes and suggestions.')
    expect(screen.getByTestId('harness-move')).toHaveTextContent('Its old messages go to your Claude Code sign-in. Approvals stay as they are.')

    const button = screen.getByRole('button', { name: 'Move this chat to Claude Code' })
    button.focus()
    fireEvent.click(button)
    await waitFor(() => expect(button).toHaveAccessibleName('Stay on Kiro Agent'))
    expect(api.chatHarnessMove).toHaveBeenLastCalledWith({ slot: 's1', to: 'claude' })
    expect(screen.getByRole('status')).toHaveTextContent('Agent harness: Claude Code, from your next message on.')
    expect(button).toHaveFocus()

    answerWith(STAYS)
    fireEvent.click(button)
    await waitFor(() => expect(button).toHaveAccessibleName('Move this chat to Claude Code'))
    expect(api.chatHarnessMove).toHaveBeenLastCalledWith({ slot: 's1', stay: true })
  })

  it('says what becomes of Approve for me instead of leaving approvals as they are', () => {
    show(STAYS, 'menu_approve_for_me')
    expect(screen.getByTestId('harness-move')).toHaveTextContent('Claude Code has no Approve for me, so this chat asks as in Normal there.')
    expect(screen.getByTestId('harness-move')).not.toHaveTextContent('Approvals stay as they are.')
  })

  it.each([
    ['people', "This chat can't move to Claude Code, because other people wrote in it."],
    ['channel', "This chat can't move to Claude Code, because it's linked to a chat app."],
  ] as const)('gives the reason instead of a button when blocked by %s', (blocked, text) => {
    show({ ...STAYS, blocked })
    expect(screen.getByTestId('harness-move')).toHaveTextContent(text)
    expect(screen.queryByRole('button')).toBeNull()
  })

  it.each([
    [409, 'default_harness_changed', 'The default harness has changed. Nothing was moved. Please look again.'],
    [409, 'chat_work_running', "Something still runs in this chat. Stop it, or wait until it's done."],
    [409, 'chat_move_not_offered', "This chat can't move to Claude Code, because other people wrote in it."],
    [404, 'slot_not_found', 'the server said this'],
  ])('shows a refused press (%s %s) and keeps the button', async (status, code, text) => {
    vi.spyOn(api, 'chatHarnessMove').mockRejectedValue(new ApiError(status, 'the server said this', JSON.stringify({ code })))
    show(STAYS)
    fireEvent.click(screen.getByRole('button', { name: 'Move this chat to Claude Code' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(text)
    expect(screen.getByRole('button', { name: 'Move this chat to Claude Code' })).toBeEnabled()
  })

  it('tells a teammate which harness the chat runs on, and offers nothing', async () => {
    isOwner(false)
    show(STAYS)
    await waitFor(() => expect(screen.queryByRole('button')).toBeNull())
    expect(screen.getByRole('status')).toHaveTextContent('Agent harness: Kiro Agent')
    expect(screen.getByTestId('harness-move')).toHaveTextContent('New chats run on Claude Code, which still reads old ones for titles, memory notes and suggestions.')
    expect(screen.getByTestId('harness-move')).not.toHaveTextContent('sign-in')
  })

  it('shows and asks nothing for a chat on the default harness', () => {
    show()
    expect(screen.queryByTestId('harness-move')).toBeNull()
    expect(api.viewerOwnerOk).not.toHaveBeenCalled()
  })
})
