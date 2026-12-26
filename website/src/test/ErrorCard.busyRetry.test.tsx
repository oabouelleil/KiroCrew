import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, screen, waitFor } from '@testing-library/react'

type CancelAnswer = { ok: boolean; cancelled: boolean; started?: boolean }
const client = vi.hoisted(() => ({
  cancelLimitContinue: vi.fn<(slot: string) => Promise<CancelAnswer>>(),
}))
vi.mock('../api/client', () => ({ api: client }))

import { ErrorCard } from '../pages/chat/ErrorCard'
import { fmtTime } from '../i18n/format'
import { sseSlots } from '../store/dashboardSlice'
import type { ChatSlot } from '../types'
import { createTestStore, renderWithProviders } from './helpers'

type Wait = NonNullable<ChatSlot['busy_retry']>
type CardProps = Partial<Parameters<typeof ErrorCard>[0]>

// Fixed instants far from now, so the test pins no clock.
const FIRST: Wait = { at: '2096-10-02T09:46:00+00:00', try: 1, of: 3, soon: false }
const SECOND: Wait = { at: '2096-10-02T10:01:00+00:00', try: 2, of: 3, soon: false }
const FIRST_LINE = `Tries again by itself at ${fmtTime(FIRST.at)} (1 of 3).`
const SECOND_LINE = `Tries again by itself at ${fmtTime(SECOND.at)} (2 of 3).`
const CANCEL = 'Cancel automatic continue'

const slotRow = (wait?: Wait) => ({ key: 's1', messages: 1, running: false, ...(wait ? { busy_retry: wait } : {}) }) as ChatSlot

const chat = (props: CardProps) => (
  <>
    <ErrorCard content="The model service is busy." onContinue={() => undefined} busyRetrySlot="s1" {...props} />
    <textarea aria-label="Message" />
  </>
)

function card(wait?: Wait, props: CardProps = {}) {
  const store = createTestStore()
  store.dispatch(sseSlots([slotRow(wait)]))
  const view = renderWithProviders(chat(props), { store })
  return {
    ...view,
    /** The gateway's next slot summary. */
    push: (next?: Wait) => act(() => { store.dispatch(sseSlots([slotRow(next)])) }),
  }
}

const line = () => screen.queryByTestId('error-card-busy-retry')
const cancel = () => screen.queryByTestId('error-card-busy-retry-cancel')
const resume = () => screen.getByTestId('error-card-continue')
const buttons = () => screen.queryAllByRole('button').map(button => button.textContent)

/** Press Cancel the way a keyboard does: with the focus on it. */
function pressCancel() {
  cancel()!.focus()
  fireEvent.click(cancel()!)
}

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

describe('ErrorCard — a chat that tries again by itself after a busy service', () => {
  it.each([
    ['when the next try comes', FIRST, FIRST_LINE],
    ['no time while the try waits for something else', { ...SECOND, soon: true }, 'Tries again by itself soon (2 of 3).'],
  ])('says %s, with Resume and Cancel under it', (_label, wait, text) => {
    card(wait)
    expect(screen.getByRole('status')).toBe(line())
    expect(line()?.textContent).toBe(text)
    expect(buttons()).toEqual(['Resume', CANCEL])
  })

  it('says that the last try failed too, with Resume alone', () => {
    card(undefined, { meta: { busy_try: 3, busy_retry_ended: true } })
    expect(line()?.textContent).toBe('Still busy after 45 minutes.')
    expect(buttons()).toEqual(['Resume'])
  })

  it.each<[string, Wait | undefined, CardProps]>([
    ['a plain error', undefined, {}],
    ['a failed try with none after it', undefined, { meta: { busy_try: 2 } }],
    ['a usage limit, which has its own row', FIRST, { meta: { kind: 'usage_limit', reset_at: FIRST.at }, limitContinueSlot: 's1' }],
  ])('leaves the card of %s as it is', (_label, wait, props) => {
    const drawn = card(wait, props).container.innerHTML
    cleanup()
    expect(card(wait, { ...props, busyRetrySlot: undefined }).container.innerHTML).toBe(drawn)
  })

  it('changes the time in the same status line, and moves no focus', () => {
    const { push } = card(FIRST)
    const status = line()
    resume().focus()
    push(SECOND)
    expect(line()).toBe(status)
    expect(status?.textContent).toBe(SECOND_LINE)
    expect(resume()).toHaveFocus()
    // The try goes by itself: nobody pressed Cancel, so its going hands on no focus.
    cancel()!.focus()
    push()
    expect(line()).toBeNull()
    expect(resume()).not.toHaveFocus()
  })

  it('cancels the try and gives the focus to Resume', async () => {
    client.cancelLimitContinue.mockResolvedValue({ ok: true, cancelled: true })
    const { push } = card(FIRST)
    pressCancel()
    await waitFor(() => expect(cancel()).toBeNull())
    expect(client.cancelLimitContinue).toHaveBeenCalledWith('s1')
    expect(line()).toBeNull()
    expect(resume()).toHaveFocus()
    // A new wait after that is another one: it shows.
    push(SECOND)
    expect(line()?.textContent).toBe(SECOND_LINE)
  })

  it('gives the focus to Resume when the summary drops the try before the answer is there', async () => {
    let answer!: (value: CancelAnswer) => void
    client.cancelLimitContinue.mockReturnValue(new Promise(resolve => { answer = resolve }))
    const { push } = card(FIRST)
    pressCancel()
    await waitFor(() => expect(cancel()).toHaveAttribute('aria-busy', 'true'))
    expect(cancel()).toHaveFocus()
    push()
    expect(resume()).toHaveFocus()
    await act(async () => { answer({ ok: true, cancelled: true }) })
    expect(line()).toBeNull()
    expect(resume()).toHaveFocus()
  })

  it('leaves the focus with a reader who moved on after pressing Cancel', async () => {
    client.cancelLimitContinue.mockResolvedValue({ ok: true, cancelled: true })
    card(FIRST)
    pressCancel()
    screen.getByLabelText('Message').focus()
    await waitFor(() => expect(cancel()).toBeNull())
    expect(screen.getByLabelText('Message')).toHaveFocus()
  })

  it('says when Cancel came too late and offers nothing, until that try has failed as well', async () => {
    client.cancelLimitContinue.mockResolvedValue({ ok: true, cancelled: false, started: true })
    const { push, rerender } = card(FIRST)
    pressCancel()
    await waitFor(() => expect(line()?.textContent).toBe('The automatic continue had already started. It was not cancelled.'))
    expect(buttons()).toEqual([])
    push()
    expect(buttons()).toEqual([])
    rerender(chat({ meta: { busy_try: 1 } }))
    expect(line()).toBeNull()
    expect(buttons()).toEqual(['Resume'])
    push(SECOND)
    expect(line()?.textContent).toBe(SECOND_LINE)
    expect(buttons()).toEqual(['Resume', CANCEL])
  })

  it('says that Cancel failed and keeps the try, both buttons and the focus', async () => {
    client.cancelLimitContinue.mockRejectedValue(new Error('offline'))
    card(FIRST)
    pressCancel()
    expect(await screen.findByTestId('error-card-busy-retry-cancel-failed')).toHaveTextContent(
      'Could not cancel the automatic continue. Try again.',
    )
    expect(line()?.textContent).toBe(FIRST_LINE)
    expect(resume()).toBeVisible()
    expect(cancel()).toHaveFocus()
  })

  it('keeps Cancel on a card that cannot be resumed right now', async () => {
    client.cancelLimitContinue.mockResolvedValue({ ok: true, cancelled: true })
    card(FIRST, { onContinue: undefined })
    expect(line()?.textContent).toBe(FIRST_LINE)
    expect(buttons()).toEqual([CANCEL])
    pressCancel()
    await waitFor(() => expect(cancel()).toBeNull())
    expect(line()).toBeNull()
  })
})
