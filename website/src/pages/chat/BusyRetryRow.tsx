import { useLayoutEffect, useState, type ReactNode, type RefObject } from 'react'
import { useMutation } from '@tanstack/react-query'
import { X } from 'lucide-react'

import { api } from '../../api/client'
import ErrorNotice from '../../components/ErrorNotice'
import { Btn } from '../../components/ui'
import { fmtTime } from '../../i18n/format'
import { i18nT } from '../../i18n/t'
import { slotRowByKey } from '../../store/slotIndex'
import { useAppSelector } from '../../store'
import type { ChatMessage } from '../../types'

/**
 * What a plain error card adds while its chat tries again by itself after a busy service:
 * a line saying when the next try comes, with Cancel beside the card's own Resume
 * (`children`), or that the last try failed too. Otherwise it draws Resume alone.
 *
 * Whether a try is ahead is the gateway's to say (`busy_retry` in the slot summary); what
 * the tries left behind is on the card's row (`meta`). A Cancel hides its try at once. One
 * the gateway answers with `started` came too late: as in `LimitContinueRow`, the line says
 * so and nothing is offered.
 *
 * The parts are siblings in the card's wrapping row, so Resume stays the same button, and
 * keeps its focus, while the others come and go.
 */
export function BusyRetryRow({ slot, meta, resumeRef, children }: {
  slot: string
  meta: ChatMessage['meta']
  resumeRef?: RefObject<HTMLButtonElement>
  children?: ReactNode
}) {
  const held = useAppSelector((s) => slotRowByKey(s.dashboard.slots, slot)?.busy_retry)
  const { busy_try: tried, busy_retry_ended: ended } = (meta ?? {}) as { busy_try?: number; busy_retry_ended?: boolean }
  const [cancelled, setCancelled] = useState<{ at?: string; tried?: number; started?: boolean } | null>(null)
  const cancel = useMutation({
    mutationFn: () => api.cancelLimitContinue(slot),
    onSuccess: (answer) => setCancelled({ at: held?.at, tried, started: answer.started }),
  })
  const wait = held && held.at !== cancelled?.at ? held : undefined
  const started = !wait && !ended && cancelled?.started && cancelled.tried === tried
  // The pressed Cancel goes away at the answer or at the next summary, whichever is first:
  // Resume takes the focus it held, unless the reader has moved on.
  const pressed = cancel.isPending || cancel.isSuccess
  useLayoutEffect(() => {
    if (pressed && !wait && document.activeElement === document.body) resumeRef?.current?.focus()
  }, [pressed, wait, resumeRef])
  const line = wait
    ? i18nT(wait.soon ? 'pages.chat.errorCard.busy_retry_soon' : 'pages.chat.errorCard.busy_retry_at', { time: fmtTime(wait.at), try: wait.try, of: wait.of })
    : ended
      ? i18nT('pages.chat.errorCard.busy_retry_ended')
      : started && i18nT('pages.chat.errorCard.limit_continue_started')
  return (
    <>
      {line && <div className="basis-full text-[12px] leading-5 text-muted" role="status" data-testid="error-card-busy-retry">{line}</div>}
      {!started && children}
      {wait && (
        <Btn
          type="button"
          busy={cancel.isPending}
          onClick={() => cancel.mutate()}
          className="text-[12px] leading-5 font-medium text-balance px-3 border-none ring-1 ring-inset ring-border"
          data-testid="error-card-busy-retry-cancel"
        >
          <X size={12} className="lucide-inline shrink-0" aria-hidden="true" />
          {i18nT('pages.chat.errorCard.limit_continue_cancel')}
        </Btn>
      )}
      {wait && cancel.isError && (
        <div className="basis-full">
          <ErrorNotice
            message={i18nT('pages.chat.errorCard.busy_retry_cancel_failed')}
            variant="inline"
            noHandoffReason="This card exists because the service the chat's agent runs on is busy; an Ask-the-agent chat would be refused the same way."
            testId="error-card-busy-retry-cancel-failed"
          />
        </div>
      )}
    </>
  )
}
