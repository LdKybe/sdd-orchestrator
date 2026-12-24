import '@testing-library/jest-dom/vitest'
import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import type { SpecTarget } from '../lib/host'
import { fetchRoutes, type RouteInit, server } from '@/test/msw'
import { webChatHost } from './web-chat'

const handlers = new Map<string, () => Response | Promise<Response>>()
const fetchMock = vi.fn(async (url: string, init?: RouteInit) => {
  const handler = handlers.get(`${init?.method ?? 'GET'} ${url}`)
  if (!handler) throw Error(`想定外のリクエスト ${init?.method ?? 'GET'} ${url}`)
  return handler()
})
const json = (key: string, data: unknown, status = 200) => handlers.set(key, () => Response.json(data, { status }))
const bodies = (url: string) =>
  fetchMock.mock.calls.filter(([path]) => path === url).map(([, init]) => JSON.parse(String(init?.body)) as unknown)

const OWNER = 'GET /api/plugins/kiro/projects/alpha/specs/cart/owner'
const MESSAGES = '/api/sessions/s-1/messages'
const chat: SpecTarget = { session: 's-1', name: 'カートを作る', orchestrating: true, ended: false }

beforeEach(() => {
  server.use(fetchRoutes(fetchMock))
  json('GET /api/chat/options', {
    models: [{ id: 'opus', label: 'Opus', efforts: ['high'] }], default_model: 'opus', efforts: ['high'], default_effort: 'high',
  })
})
afterEach(() => {
  cleanup()
  localStorage.clear()
  handlers.clear()
  fetchMock.mockClear()
})

it('スペックを進めている会話を、統括の印の有無と一緒に返す', async () => {
  json(OWNER, { owner: { agent: 's-1', name: 'カートを作る', ended: false, orchestrating: true } })
  expect(await webChatHost.fetchTarget('alpha', 'cart')).toEqual(chat)
  json(`${OWNER}?agent=s-1`, { owner: null })
  expect(await webChatHost.fetchTarget('alpha', 'cart', 's-1')).toBeNull()
})

it('会話を開くアドレスを返す', () => {
  expect(webChatHost.conversationPath?.(chat)).toBe('/chat/s-1')
})

async function send(target: SpecTarget | null) {
  const { result } = renderHook(() => webChatHost.useSend(target))
  await act(async () => {})
  return result.current('続き: cart')
}

it('会話へ、その会話で選んだモデルと権限で送る', async () => {
  localStorage.setItem('agent-chat:permission', 'accept_edits')
  json('GET /api/sessions/s-1/model', { model: 'opus', effort: 'high' })
  json(`POST ${MESSAGES}`, { session_id: 's-1', item_id: 'i', after: 1 })
  expect(await send(chat)).toBe(true)
  expect(bodies(MESSAGES)).toEqual([
    { message: '続き: cart', images: [], model: 'opus', effort: 'high', permission: 'accept_edits' },
  ])
})

it('送れなかったときは false を返す', async () => {
  json('GET /api/sessions/s-1/model', { model: null, effort: null })
  json(`POST ${MESSAGES}`, { detail: 'down' }, 500)
  expect(await send(chat)).toBe(false)
})

it.each([['居ない', null], ['終了している', { ...chat, ended: true }]])('送る会話が%sときは、送らずに false を返す', async (_, target) => {
  expect(await send(target)).toBe(false)
  expect(bodies(MESSAGES)).toEqual([])
})

it('作業中の会話があるかを返す', async () => {
  json('GET /api/projects/alpha/running', { running: true })
  const { result } = renderHook(() => webChatHost.useWorking('alpha'))
  await act(async () => {})
  expect(result.current).toBe(true)
})

it('作業用フォルダのブランチの名前を、会話の情報から引く', async () => {
  json('GET /api/sessions/s-1/info', { project: 'alpha', worktree: { path: '/w/c', branch: 'chat/s-1', exists: true }, ended: false, archived_at: null, blocked: null })
  expect(await webChatHost.fetchBranch?.('s-1')).toBe('chat/s-1')
})

it('作業用フォルダの無い会話と、情報を読めないときは null を返す', async () => {
  json('GET /api/sessions/s-1/info', { project: 'alpha', worktree: null, ended: false, archived_at: null, blocked: null })
  expect(await webChatHost.fetchBranch?.('s-1')).toBeNull()
  json('GET /api/sessions/s-2/info', { detail: 'down' }, 500)
  expect(await webChatHost.fetchBranch?.('s-2')).toBeNull()
})
