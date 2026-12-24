import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import type { ConversationKiro, QaCandidate } from '../api'
import { REFETCH_DELAY_MS, resetConversationKiro, useConversationKiro } from './conversation'
import { fetchRoutes, server } from '@/test/msw'

const SUMMARY = '/api/plugins/kiro/sessions/s1/summary'
const SPECS = '/api/plugins/kiro/projects/alpha/specs'
const candidate = (name: string, unanswered: number): QaCandidate => {
  const path = `.kiro/specs/${name}/qa`
  return { path, folder: path, revision: 1, name, unanswered, own: true, agent: null }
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
const calls = (url: string) => fetchMock.mock.calls.filter(([u]) => u === url).length

function hook(revision = 0, sessionId = 's1') {
  return renderHook((props: { revision: number }) =>
    useConversationKiro({ sessionId, project: 'alpha', revision: props.revision }), { initialProps: { revision } })
}
const settle = () => act(async () => { await vi.advanceTimersByTimeAsync(0) })

beforeEach(() => {
  vi.useFakeTimers()
  server.use(fetchRoutes(fetchMock))
})
afterEach(() => {
  resetConversationKiro()
  handlers.clear()
  fetchMock.mockClear()
  vi.useRealTimers()
})

it('はじめはすぐ読み、QA の記録と、実在するスペックだけを書いた順に、未回答の数と返す', async () => {
  json(SUMMARY, summary([candidate('cart', 2)], ['cart', 'gone', 'auth']))
  json(SPECS, { specs: [spec('auth'), spec('cart')] })
  const { result } = hook()
  expect(result.current).toBeNull()
  await settle()

  expect(result.current).toEqual({ qas: [candidate('cart', 2)], specs: ['cart', 'auth'], agent: undefined })
})

it('出来事の番号が変わると 400 ms 待って取り直し、続けて変わった分は 1 回にまとめる', async () => {
  json(SUMMARY, summary([]))
  const { result, rerender } = hook(0)
  await settle()
  expect(calls(SUMMARY)).toBe(1)

  json(SUMMARY, summary([candidate('cart', 1)]))
  rerender({ revision: 1 })
  rerender({ revision: 2 })
  await act(async () => { await vi.advanceTimersByTimeAsync(REFETCH_DELAY_MS - 1) })
  expect(calls(SUMMARY)).toBe(1)
  rerender({ revision: 3 })
  await act(async () => { await vi.advanceTimersByTimeAsync(REFETCH_DELAY_MS) })

  expect(calls(SUMMARY)).toBe(2)
  expect(result.current?.qas).toEqual([candidate('cart', 1)])
})

it('同じ会話のフックは、1 つの取り直しを共有する', async () => {
  json(SUMMARY, summary([candidate('cart', 0)]))
  const a = hook()
  const b = hook()
  await settle()

  expect(calls(SUMMARY)).toBe(1)
  expect(a.result.current).toEqual(b.result.current)
})

it('スペックを書いていない会話では、スペックの一覧を取らない', async () => {
  json(SUMMARY, summary([candidate('cart', 0)]))
  hook()
  await settle()
  expect(calls(SPECS)).toBe(0)
})

it('候補が変わらなければスペックの一覧を取り直さず、変われば取り直す', async () => {
  json(SUMMARY, summary([], ['cart']))
  json(SPECS, { specs: [spec('cart'), spec('auth')] })
  const { result, rerender } = hook(0)
  await settle()
  rerender({ revision: 1 })
  await act(async () => { await vi.advanceTimersByTimeAsync(REFETCH_DELAY_MS) })
  expect(calls(SPECS)).toBe(1)

  json(SUMMARY, summary([], ['cart', 'auth']))
  rerender({ revision: 2 })
  await act(async () => { await vi.advanceTimersByTimeAsync(REFETCH_DELAY_MS) })
  expect(calls(SPECS)).toBe(2)
  expect(result.current?.specs).toEqual(['cart', 'auth'])
})

it('スペックの一覧が取れないときは、リンクにするスペックを空にする', async () => {
  json(SUMMARY, summary([], ['cart']))
  handlers.set(SPECS, () => Response.json({ detail: 'boom' }, { status: 500 }))
  const { result } = hook()
  await settle()
  expect(result.current?.specs).toEqual([])
})

it('作業用フォルダのある会話は、そのフォルダでスペックを確かめ、指定を返す', async () => {
  json(SUMMARY, summary([], ['cart'], { worktree_agent: 's1' }))
  json(`${SPECS}?agent=s1`, { specs: [spec('cart')] })
  const { result } = hook()
  await settle()

  expect(result.current).toMatchObject({ specs: ['cart'], agent: 's1' })
  expect(calls(SPECS)).toBe(0)
})

it('読めなかったときは前の値を保つ', async () => {
  json(SUMMARY, summary([candidate('cart', 1)]))
  const { result, rerender } = hook(0)
  await settle()
  handlers.set(SUMMARY, () => Response.json({ detail: 'boom' }, { status: 500 }))
  rerender({ revision: 1 })
  await act(async () => { await vi.advanceTimersByTimeAsync(REFETCH_DELAY_MS) })

  expect(result.current).toMatchObject({ qas: [candidate('cart', 1)] })
})

it('会話を開き直すと、出来事の番号が前と同じでもすぐ読み直す', async () => {
  json(SUMMARY, summary([]))
  const first = hook(0)
  await settle()
  first.unmount()

  // 会話の画面の外 (スペックの画面など) で回答した。開き直した会話の出来事の番号は、また 0 から
  json(SUMMARY, summary([candidate('cart', 3)], ['cart']))
  json(SPECS, { specs: [spec('cart')] })
  const second = hook(0)
  await settle()

  expect(calls(SUMMARY)).toBe(2)
  expect(second.result.current).toEqual({ qas: [candidate('cart', 3)], specs: ['cart'], agent: undefined })
})

it('はじめの読み込みに失敗した会話も、開き直すと読める', async () => {
  handlers.set(SUMMARY, () => Response.json({ detail: 'boom' }, { status: 500 }))
  const first = hook(0)
  await settle()
  expect(first.result.current).toBeNull()
  first.unmount()

  json(SUMMARY, summary([candidate('cart', 1)]))
  const second = hook(0)
  await settle()
  expect(second.result.current).toMatchObject({ qas: [candidate('cart', 1)] })
})

it('同じ会話のフックが 1 つでも残っていれば、ほかが外れても読み直さず、待っている取り直しも続ける', async () => {
  json(SUMMARY, summary([]))
  const a = hook(0)
  const b = hook(0)
  await settle()
  a.rerender({ revision: 1 })
  b.unmount()
  await act(async () => { await vi.advanceTimersByTimeAsync(REFETCH_DELAY_MS) })
  expect(calls(SUMMARY)).toBe(2)
})
