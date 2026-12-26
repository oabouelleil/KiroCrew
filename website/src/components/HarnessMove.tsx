import { useMutation } from '@tanstack/react-query'

import { acpBackendName } from '../api/acpBackend'
import { apiErrorCode } from '../api/apiError'
import { api } from '../api/client'
import { useOwnerOnlyAction } from '../hooks/sharedCrew/useOwnerOnlyAction'
import { i18nT } from '../i18n/t'
import { useAppDispatch, useAppSelector } from '../store'
import { fetchSlots } from '../store/dashboardSlice'
import { slotRowByKey } from '../store/slotIndex'
import type { ChatSlot } from '../types'
import ErrorNotice from './ErrorNotice'
import { Btn } from './ui'

/** What the press does to the chat, in the words of the place that offers it. */
const EFFECT_KEY = {
  menu: 'components.harnessMove.effect_menu',
  menu_approve_for_me: 'components.harnessMove.effect_menu_approve_for_me',
  gone: 'components.harnessMove.effect',
  sign_in: 'components.harnessMove.effect_then',
  limit: 'components.harnessMove.effect_then',
} as const

/** The gateway's refusals of a press; any other failure is shown in its own words. */
const REFUSED_KEY = {
  default_harness_changed: 'components.harnessMove.default_changed',
  chat_work_running: 'components.harnessMove.still_running',
  chat_move_not_offered: 'components.harnessMove.blocked_people',
} as const

interface Props {
  slot: string
  place: keyof typeof EFFECT_KEY
}

/**
 * Moves a chat that stays on another agent harness than the default over to it with the
 * chat's next message, and takes that back until then. The press is the owner's; anybody
 * else reads in the model menu which harness the chat runs on.
 */
export default function HarnessMove({ slot, place }: Props) {
  const staysOn = useAppSelector((s) => slotRowByKey(s.dashboard.slots, slot)?.stays_on)
  return staysOn ? <Move slot={slot} place={place} staysOn={staysOn} /> : null
}

function Move({ slot, place, staysOn }: Props & { staysOn: NonNullable<ChatSlot['stays_on']> }) {
  const { moving, blocked } = staysOn
  const held = useOwnerOnlyAction('chat_harness.move')
  const dispatch = useAppDispatch()
  const press = useMutation({
    mutationFn: async (move: boolean) => {
      await api.chatHarnessMove(move ? { slot, to: staysOn.default } : { slot, stay: true })
      await dispatch(fetchSlots())
    },
  })
  const names = { harness: acpBackendName({ id: staysOn.default }), current: acpBackendName({ id: staysOn.harness }) }
  const inMenu = place === 'menu' || place === 'menu_approve_for_me'
  if (held && !inMenu) return null
  const code = apiErrorCode(press.error)
  return (
    <div
      className={`flex flex-col items-start gap-1 text-[12px] leading-5 text-muted [overflow-wrap:anywhere] ${inMenu ? 'shrink-0 border-b border-border px-1.5 pt-1.5 pb-2' : 'mt-1 w-full self-center'}`}
      data-testid="harness-move"
    >
      <div role="status" className="text-[13px] text-text">
        {moving ? i18nT('components.harnessMove.moving', names) : inMenu && i18nT('components.harnessMove.current', names)}
      </div>
      {inMenu && !moving && <div>{i18nT('components.harnessMove.new_chats', names)}</div>}
      {held ? null : blocked && !moving ? (
        <div>{i18nT(blocked === 'people' ? 'components.harnessMove.blocked_people' : 'components.harnessMove.blocked_channel', names)}</div>
      ) : (
        <>
          {place === 'limit' && !moving && <div>{i18nT('components.harnessMove.cant_wait')}</div>}
          {/* One button for both presses, so it keeps the keyboard focus when its name changes. */}
          <Btn type="button" className="max-w-full text-left" busy={press.isPending} onClick={() => press.mutate(!moving)}>
            {i18nT(moving ? 'components.harnessMove.stay' : 'components.harnessMove.move', names)}
          </Btn>
          {!moving && <div>{i18nT(EFFECT_KEY[place], names)}</div>}
          {/* No hand-off: the chat's composer may hold an unsent draft. */}
          {press.error && (
            <ErrorNotice variant="inline" message={code in REFUSED_KEY ? i18nT(REFUSED_KEY[code as keyof typeof REFUSED_KEY], names) : press.error.message} />
          )}
        </>
      )}
    </div>
  )
}
