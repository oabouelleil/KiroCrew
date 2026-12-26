/**
 * Settings, Chat, Model once a second agent harness was used: each harness keeps its own
 * default model and effort, so the page says whose the two rows are, and every save names
 * the harness its row was shown for.
 */
vi.mock('@radix-ui/react-select', async () => await import('./__mocks__/@radix-ui/react-select'))

import { MemoryRouter } from 'react-router-dom'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { act, render, screen, fireEvent, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Provider } from 'react-redux'

const { patchConfigMock, kirocrewConfigMock, modelsMock } = vi.hoisted(() => ({
  patchConfigMock: vi.fn(),
  kirocrewConfigMock: vi.fn(),
  modelsMock: vi.fn(),
}))

vi.mock('../api/client', () => ({
  api: {
    dashboardConfig: () => Promise.resolve({ restore_sessions: false, restore_window_minutes: 30, merge_queued_messages: false, widget_density: 'more' }),
    kirocrewConfig: kirocrewConfigMock,
    models: modelsMock,
    patchConfig: patchConfigMock,
    tipsStatus: () => Promise.resolve({ enabled_config: true, opted_out: false }),
    featureVideoStatus: () => Promise.resolve({
      enabled: true, download_enabled: false, release: 'r1', cached: 0, total: 0, downloading: null,
    }),
  },
}))

import { ApiError } from '../api/apiError'
import { ChatPanel } from '../pages/settings/ChatPanel'
import { UIModeProvider } from '../hooks/useUIMode'
import { createTestStore } from './helpers'

const NOTE = /Each agent harness keeps its own default model and reasoning effort\./
const KIRO = { acp_backend: 'kas', model: 'claude-opus-4.8', reasoning_effort: 'high' }
const CLAUDE = { acp_backend: 'claude', model: 'claude-haiku-4.5', reasoning_effort: 'max' }
const MAP = { harness_defaults: { in_use: 'claude', kas: { model: 'claude-opus-4.8' }, claude: { model: 'claude-haiku-4.5' } } }

const serve = (agent: Record<string, unknown>) => kirocrewConfigMock.mockImplementation(() => Promise.resolve({ agent }))

function open() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <MemoryRouter initialEntries={['/settings?tab=chat&sub=models']}>
      <Provider store={createTestStore()}>
        <QueryClientProvider client={qc}>
          <UIModeProvider><ChatPanel /></UIModeProvider>
        </QueryClientProvider>
      </Provider>
    </MemoryRouter>,
  )
  return qc
}

async function pick(row: string, option: string) {
  const trigger = await screen.findByRole('combobox', { name: row })
  await waitFor(() => expect(trigger).not.toHaveAttribute('data-disabled'))
  fireEvent.click(trigger)
  fireEvent.click(await screen.findByRole('option', { name: option }))
  return trigger
}

beforeEach(() => {
  patchConfigMock.mockReset().mockResolvedValue({})
  modelsMock.mockReset().mockResolvedValue([
    { model_name: 'auto' }, { model_name: 'claude-opus-4.8' }, { model_name: 'claude-haiku-4.5' }, { model_name: 'claude-sonnet-5' },
  ])
})

describe('ChatPanel: a default model and effort per harness', () => {
  it('adds nothing to the page while one harness was used', async () => {
    serve({ ...CLAUDE, harness_defaults: {} })
    open()
    expect(await screen.findByText('claude-haiku-4.5')).toBeInTheDocument()
    expect(screen.queryByText(NOTE)).not.toBeInTheDocument()
  })

  it('says whose defaults the rows are once a second harness was used', async () => {
    serve({ ...CLAUDE, ...MAP })
    open()
    expect(await screen.findByText(NOTE)).toHaveTextContent(/^For Claude Code\./)
  })

  it.each([
    ['Default Model', 'claude-sonnet-5', 'agent.model', 'claude-sonnet-5'],
    ['Default Reasoning Effort', 'Low', 'agent.reasoning_effort', 'low'],
  ])('saves %s for the harness the row is shown for', async (row, option, path, value) => {
    serve({ ...KIRO, ...MAP })
    open()
    await pick(row, option)
    await waitFor(() => expect(patchConfigMock).toHaveBeenCalledWith(path, value, { harness: 'kas' }))
  })

  it('offers the models of the new harness after a switch elsewhere', async () => {
    serve({ ...KIRO, ...MAP })
    const qc = open()
    expect(await screen.findByText(NOTE)).toHaveTextContent(/^For Kiro Agent\./)

    serve({ ...CLAUDE, ...MAP })
    modelsMock.mockResolvedValue([{ model_name: 'auto' }, { model_name: 'claude-haiku-4.5' }, { model_name: 'only-on-claude-code' }])
    await act(() => qc.invalidateQueries({ queryKey: ['kirocrewConfig'] }))

    expect(await screen.findByText(NOTE)).toHaveTextContent(/^For Claude Code\./)
    fireEvent.click(await screen.findByRole('combobox', { name: 'Default Model' }))
    expect(await screen.findByRole('option', { name: 'only-on-claude-code' })).toBeInTheDocument()
    expect(screen.queryByRole('option', { name: 'claude-opus-4.8' })).not.toBeInTheDocument()
  })

  it('shows the new harness and its own pick when a switch elsewhere refused the save', async () => {
    serve({ ...KIRO, ...MAP })
    open()
    expect(await screen.findByText(NOTE)).toHaveTextContent(/^For Kiro Agent\./)

    const reason = 'The default agent harness is now Claude Code.'
    patchConfigMock.mockRejectedValueOnce(new ApiError(409, reason, JSON.stringify({ error: reason, code: 'harness_changed' })))
    serve({ ...CLAUDE, ...MAP })
    const lists = modelsMock.mock.calls.length
    const trigger = await pick('Default Model', 'claude-sonnet-5')

    expect(await screen.findByText(`Failed to save default model: ${reason}`)).toBeInTheDocument()
    await waitFor(() => expect(trigger).toHaveTextContent('claude-haiku-4.5'))
    expect(screen.getByText(NOTE)).toHaveTextContent(/^For Claude Code\./)
    await waitFor(() => expect(modelsMock.mock.calls.length).toBeGreaterThan(lists))

    await pick('Default Model', 'claude-sonnet-5')
    await waitFor(() => expect(patchConfigMock).toHaveBeenLastCalledWith('agent.model', 'claude-sonnet-5', { harness: 'claude' }))
  })
})
