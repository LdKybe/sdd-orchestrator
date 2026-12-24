import '@testing-library/jest-dom/vitest'
import { act, cleanup, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import type { ChatPanelProps } from '@/plugin-host/types'
import type { ConversationKiro, QaCandidate } from '../api'
import { resetConversationKiro } from './conversation'
import plugin from '../index'
import { fetchRoutes, server } from '@/test/msw'

const qaButton = plugin.chatPanels!.qa

const SUMMARY = '/api/plugins/kiro/sessions/s1/summary'
const SPECS = '/api/plugins/kiro/projects/alpha/specs'
const candidate = (name: string, overrides: Partial<QaCandidate> = {}): QaCandidate => {
  const path = `.kiro/specs/${name}/qa`
  return { path, folder: path, revision: 1, name, unanswered: 1, own: true, agent: null, ...overrides }
}
/** 会話の要約。qa と unanswered は、サーバーと同じく候補の先頭 */
const summary = (qas: QaCandidate[], specs: string[] = [], overrides: Partial<ConversationKiro> = {}): ConversationKiro => ({
  qa: qas[0] ?? null, qas, specs, unanswered: qas[0]?.unanswered ?? null, orchestrating: false, worktree_agent: null, ...overrides,
})
const spec = (name: string) => ({ name, phase: null, approvals: null, tasks: { state: 'none', done: 0, total: 0 }, updated_at: 1, change_size: null, archived_at: null })
const handlers = new Map<string, () => Response | Promise<Response>>()
const fetchMock = vi.fn(async (url: string) => {
  const handler = handlers.get(url)
  if (!handler) throw Error(`想定外のリクエスト ${url}`)
  return handler()
})
const json = (url: string, data: unknown) => handlers.set(url, () => Response.json(data))

const props: ChatPanelProps = { project: 'alpha', sessionId: 's1', revision: 0, working: false, send: async () => true }
const ROW_ITEM = { 'data-row-item': '' } as const
const { Toggle } = qaButton

async function show() {
  await act(async () => {
    render(<MemoryRouter><div data-testid="row"><Toggle {...props} open={false} onToggle={() => {}} rowItem={ROW_ITEM} /></div></MemoryRouter>)
  })
  await act(async () => {})
}
const row = () => screen.getByTestId('row')

beforeEach(() => {
  server.use(fetchRoutes(fetchMock))
})
afterEach(() => {
  cleanup()
  resetConversationKiro()
  handlers.clear()
  fetchMock.mockClear()
})

it('入力欄の上の行に、進めているスペックへのリンクと、QA に答える画面へのリンク「QA を開く(未回答 n)」を、この並びで 1 つずつ出す', async () => {
  json(SUMMARY, summary([candidate('cart', { unanswered: 2 })], ['cart']))
  json(SPECS, { specs: [spec('cart')] })
  await show()

  const link = within(row()).getByRole('link', { name: 'スペック: cart' })
  expect(link).toHaveAttribute('href', '/projects/alpha/specs/cart')
  const button = within(row()).getByRole('link', { name: 'QA を開く(未回答 2)' })
  expect(button).toHaveAttribute('href', '/projects/alpha/qa/cart')
  expect(button).toHaveTextContent(/^QA2$/)
  expect(within(row()).getAllByRole('link')).toHaveLength(2)
  expect(link.compareDocumentPosition(button) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  // 行の並びを数える印を、行に並ぶ項目に付ける
  expect(screen.getByRole('navigation', { name: 'この会話のスペック' })).toHaveAttribute('data-row-item')
  expect(button).toHaveAttribute('data-row-item')
})

it('未回答が無ければ「QA を開く」とだけ出し、数は出さない', async () => {
  json(SUMMARY, summary([candidate('cart', { unanswered: 0 })]))
  await show()
  expect(within(row()).getByRole('link', { name: 'QA を開く' })).toHaveTextContent(/^QA$/)
})

it('候補が 2 つ以上あれば、先頭の QA を開き、その未回答の数を出す', async () => {
  json(SUMMARY, summary([candidate('shop', { unanswered: 3 }), candidate('cart', { unanswered: 0 })]))
  await show()
  expect(within(row()).getAllByRole('link')).toHaveLength(1)
  expect(within(row()).getByRole('link', { name: 'QA を開く(未回答 3)' })).toHaveAttribute('href', '/projects/alpha/qa/shop')
})

it('担当の会話が作業用フォルダで動いていれば、その会話の指定を QA のリンクに付ける', async () => {
  json(SUMMARY, summary([candidate('cart', { agent: 'w-1', own: false })]))
  await show()
  expect(within(row()).getByRole('link', { name: 'QA を開く(未回答 1)' })).toHaveAttribute('href', '/projects/alpha/qa/cart?agent=w-1')
})

it('QA の記録もスペックも無い会話では、行に何も出さない', async () => {
  json(SUMMARY, summary([]))
  await show()
  expect(row()).toBeEmptyDOMElement()
})

it('作業用フォルダのある会話では、スペックへのリンクに指定を付ける', async () => {
  json(SUMMARY, summary([], ['cart'], { worktree_agent: 's1' }))
  json(`${SPECS}?agent=s1`, { specs: [spec('cart')] })
  await show()
  expect(within(row()).getByRole('link', { name: 'スペック: cart' })).toHaveAttribute('href', '/projects/alpha/specs/cart?agent=s1')
})
