// SettingsSelect wraps Radix Select, which needs pointer APIs jsdom lacks.
vi.mock('@radix-ui/react-select', async () => await import('./__mocks__/@radix-ui/react-select'))

import { MemoryRouter } from 'react-router-dom'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { act, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import React from 'react'

const { kirocrewConfigMock, agentResolvedModelMock, modelsMock, patchConfigMock } = vi.hoisted(() => ({
  kirocrewConfigMock: vi.fn(),
  agentResolvedModelMock: vi.fn(),
  modelsMock: vi.fn(),
  patchConfigMock: vi.fn(() => Promise.resolve({})),
}))

vi.mock('../api/client', () => ({
  api: {
    dashboardConfig: () => Promise.resolve({ restore_sessions: false, restore_window_minutes: 30, merge_queued_messages: false, widget_density: 'more' }),
    kirocrewConfig: kirocrewConfigMock,
    kirocrewAgents: () => Promise.resolve({ agents: [{ name: 'default', model: '' }], default_agent: 'default' }),
    agentResolvedModel: agentResolvedModelMock,
    models: modelsMock,
    patchConfig: patchConfigMock,
    listApps: () => Promise.resolve([]),
    updateDashboardConfig: () => Promise.resolve({}),
    tipsStatus: () => Promise.resolve({ enabled_config: true, opted_out: false }),
    featureVideoStatus: () => Promise.resolve({ enabled: true, download_enabled: false, release: 'r1', cached: 0, total: 0, downloading: null }),
  },
}))

import { ChatPanel } from '../pages/settings/ChatPanel'
import { UIModeProvider } from '../hooks/useUIMode'
import { Provider } from 'react-redux'
import { createTestStore } from './helpers'
import type { AgentResolvedModel } from '../api/client/agents'

const OFFERED: Partial<AgentResolvedModel> = { model: 'gpt-5.5', pinned: false, reasoning_effort: 'max' }
const NO_MODEL: Partial<AgentResolvedModel> = {
  ...OFFERED, model: '', default_harness: 'kas', default_model_unapplied: 'gpt-5.5',
}
const NO_LEVEL: Partial<AgentResolvedModel> = { ...OFFERED, default_harness: 'kas', default_effort_unapplied: 'max' }

const modelNote = () => screen.queryByTestId('default-model-unapplied')
const effortNote = () => screen.queryByTestId('default-effort-unapplied')

/** Open the page on *answer*; resolves once the row shows the saved *model* and the answer is in. */
async function open(answer: Partial<AgentResolvedModel>, model = 'gpt-5.5') {
  kirocrewConfigMock.mockResolvedValue({ agent: { model, reasoning_effort: 'max', acp_backend: 'kas' } })
  agentResolvedModelMock.mockResolvedValue(answer)
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(<MemoryRouter initialEntries={['/settings?tab=chat&sub=models']}><Provider store={createTestStore()}><QueryClientProvider client={qc}><UIModeProvider><ChatPanel /></UIModeProvider></QueryClientProvider></Provider></MemoryRouter>)
  const row = await screen.findByRole('combobox', { name: 'Default Model' })
  await waitFor(() => {
    expect(row).toHaveTextContent(model)
    expect(qc.getQueryData(['resolved-model', 'default'])).toEqual(answer)
  })
  return qc
}

describe('ChatPanel — a saved default the harness does not offer', () => {
  beforeEach(() => {
    patchConfigMock.mockClear()
    modelsMock.mockResolvedValue([{ model_name: 'auto', description: 'Default' }])
  })

  it('says which saved model the harness does not offer and what to do, and keeps it saved', async () => {
    await open(NO_MODEL)

    await waitFor(() => expect(modelNote()?.textContent).toBe(
      "Kiro Agent doesn't offer the saved default model, gpt-5.5. New chats start on Kiro Agent's own default. Pick a model it offers."))
    expect(effortNote()).toBeNull()
    expect(patchConfigMock).not.toHaveBeenCalled()
  })

  it('says which saved level the harness does not offer on the saved model', async () => {
    await open(NO_LEVEL)

    await waitFor(() => expect(effortNote()?.textContent).toBe(
      "Kiro Agent doesn't offer the saved default effort, Max, on gpt-5.5. New chats start at another level. Pick a level it offers."))
    expect(modelNote()).toBeNull()
  })

  it.each<[string, Partial<AgentResolvedModel>]>([
    ['the harness offers both', OFFERED],
    ['the answer is about a model picked before the one shown', { ...NO_MODEL, default_model_unapplied: 'old' }],
    ['the answer is about a level picked before the one shown', { ...NO_LEVEL, default_effort_unapplied: 'low' }],
    ["the agent's own model runs", { ...NO_MODEL, model: 'claude-haiku-4.5' }],
    ["the agent's own model runs, which may take the level", { ...NO_LEVEL, model: 'claude-haiku-4.5' }],
    ["the agent's own effort runs", { ...NO_LEVEL, reasoning_effort: 'low', effort_pinned: true }],
  ])('adds nothing when %s', async (_when, answer) => {
    await open(answer)

    expect(modelNote()).toBeNull()
    expect(effortNote()).toBeNull()
  })

  it('does not ask for another level where the page takes none', async () => {
    await open({ ...NO_LEVEL, model: 'my-model' }, 'my-model')

    expect(screen.getByRole('combobox', { name: 'Default Reasoning Effort' })).toHaveAttribute('data-disabled')
    expect(effortNote()).toBeNull()
  })

  it('still answers when the model list failed to load', async () => {
    modelsMock.mockRejectedValue(new Error('no list'))
    await open(NO_MODEL)

    await waitFor(() => expect(modelNote()).toBeInTheDocument())
  })

  it('follows a harness switched while the page is open, and back', async () => {
    const qc = await open(OFFERED)
    expect(modelNote()).toBeNull()

    // What a `refresh` frame does after any config write.
    const refresh = (answer: Partial<AgentResolvedModel>) => act(async () => {
      agentResolvedModelMock.mockResolvedValue(answer)
      await qc.invalidateQueries({ queryKey: ['resolved-model'] })
    })
    await refresh(NO_MODEL)
    await waitFor(() => expect(modelNote()).toBeInTheDocument())
    await refresh(OFFERED)
    await waitFor(() => expect(modelNote()).toBeNull())
  })
})
