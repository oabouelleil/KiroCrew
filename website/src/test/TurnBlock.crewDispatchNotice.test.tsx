/**
 * Notice rows a collapsed turn keeps in view.
 *
 * The Crew Mode dispatch notice is never folded away with the tool steps that
 * surround it: it exists to make a mid-turn `session_create` visible, so a
 * collapsed turn (the default `collapseAllSteps`) still shows the notice row
 * and its "Open Board" button in place, between the steps before and after.
 *
 * Regression for the review finding on PR #25932: the row matches none of
 * `isVisibleInline`'s predicates, so without an `isAlwaysVisible` exemption it
 * collapses into the "Worked through N steps" pane and the feature the PR adds
 * is invisible on the default path.
 */
import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import TurnBlock from '../pages/chat/TurnBlock'
import { groupDisplayItems, applyRunningState } from '../pages/chat/groupDisplayItems'
import type { TurnItem } from '../pages/chat/types'
import type { ChatMessage } from '../types'

const renderTurnItem = (it: TurnItem): ReactNode => (
  it.kind === 'single'
    ? <div key={`m${it.msg.ts}`} data-testid={`row-${it.msg.role}`}>{it.msg.content}</div>
    : <div key={`g${it.startIdx}`} data-testid="row-group" />
)

let seq = 0
const tool = (): ChatMessage => ({ role: 'tool', content: '🔧 Running: session_create', ts: `${++seq}` })
const text = (s: string): ChatMessage => ({ role: 'assistant', content: s, ts: `${++seq}` })
const dispatchNotice = (): ChatMessage => ({
  role: 'notice', content: 'Crew members were started.', cls: 'msg msg-info', ts: `${++seq}`,
  meta: { kind: 'crew_dispatch_notice' },
})

describe('a collapsed turn', () => {
  it('keeps the crew dispatch notice row visible where it was written', () => {
    seq = 0
    const messages: ChatMessage[] = [
      { role: 'user', content: 'dispatch a reviewer', ts: `${++seq}` },
      tool(), dispatchNotice(), tool(),
      text('I started a reviewer crew member; it is listed on the Board in the side panel.'),
    ]
    const items = applyRunningState(groupDisplayItems(messages), false)
    const turn = items.find(i => i.kind === 'turn')
    expect(turn).toBeTruthy()
    const { container } = render(<TurnBlock turn={turn as never} renderItem={renderTurnItem} collapseAll disclosureKey="t" />)
    // The steps fold behind the toggle; the dispatch notice does not.
    expect(screen.getByRole('button').textContent).toMatch(/\d/)
    const row = screen.getByTestId('row-notice')
    expect(row.textContent).toBe('Crew members were started.')
    // The notice is outside the fold; the folded tool rows keep a height-0 row and drop their content.
    expect(row.closest('[data-collapsed="true"]')).toBeNull()
    expect(container.querySelectorAll('[data-collapsed="true"]')).toHaveLength(2)
    expect(screen.queryAllByTestId('row-tool')).toHaveLength(0)
  })

  it('keeps the row that says from where on another harness answers', () => {
    seq = 0
    const moved: ChatMessage = {
      role: 'notice', content: 'Runs on Claude Code from here.', cls: 'msg msg-info', ts: '1.5',
      meta: { notice: 'chat_harness_moved', notice_args: { harness: 'claude' } },
    }
    const messages: ChatMessage[] = [
      { role: 'user', content: 'go on', ts: `${++seq}` }, moved, tool(), tool(), text('Done.'),
    ]
    const turn = applyRunningState(groupDisplayItems(messages), false).find(i => i.kind === 'turn')
    render(<TurnBlock turn={turn as never} renderItem={renderTurnItem} collapseAll disclosureKey="m" />)
    expect(screen.queryAllByTestId('row-tool')).toHaveLength(0)
    expect(screen.getByTestId('row-notice').closest('[data-collapsed="true"]')).toBeNull()
  })
})
